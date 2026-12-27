terraform {
  required_version = ">= 1.8, < 2"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "4.52.0"
    }
  }
}

provider "azurerm" {
  features {}
  resource_provider_registrations = "none"
}

variable "resource_group" { type = string }
variable "region" { type = string }
variable "prefix" {
  type = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9]{4,16}$", var.prefix))
    error_message = "Use 5 to 17 lowercase letters or digits, starting with a letter."
  }
}
variable "release_digest" {
  type    = string
  default = ""
  validation {
    condition     = var.release_digest == "" || can(regex("^sha256:[0-9a-f]{64}$", var.release_digest))
    error_message = "Provide an immutable image digest or leave empty to bootstrap."
  }
}
variable "issuer" { type = string }
variable "audience" { type = string }
variable "jwks_url" { type = string }

data "azurerm_client_config" "current" {}

resource "azurerm_user_assigned_identity" "worker" {
  name                = "${var.prefix}-worker"
  resource_group_name = var.resource_group
  location            = var.region
}
resource "azurerm_container_registry" "artifacts" {
  name                = "${var.prefix}images"
  resource_group_name = var.resource_group
  location            = var.region
  sku                 = "Basic"
  admin_enabled       = false
}
resource "azurerm_key_vault" "runtime" {
  name                       = "${var.prefix}-vault"
  location                   = var.region
  resource_group_name        = var.resource_group
  tenant_id                  = data.azurerm_client_config.current.tenant_id
  sku_name                   = "standard"
  rbac_authorization_enabled = true
  purge_protection_enabled   = true
  soft_delete_retention_days = 7
}
resource "azurerm_role_assignment" "pull" {
  principal_id         = azurerm_user_assigned_identity.worker.principal_id
  scope                = azurerm_container_registry.artifacts.id
  role_definition_name = "AcrPull"
}
resource "azurerm_role_assignment" "reader" {
  principal_id         = azurerm_user_assigned_identity.worker.principal_id
  scope                = azurerm_key_vault.runtime.id
  role_definition_name = "Key Vault Secrets User"
}
resource "azurerm_container_app_environment" "qa" {
  name                = "${var.prefix}-environment"
  location            = var.region
  resource_group_name = var.resource_group
}
resource "azurerm_container_app" "api" {
  count                        = var.release_digest == "" ? 0 : 1
  name                         = "${var.prefix}-qa"
  resource_group_name          = var.resource_group
  container_app_environment_id = azurerm_container_app_environment.qa.id
  revision_mode                = "Single"
  depends_on                   = [azurerm_role_assignment.pull, azurerm_role_assignment.reader]
  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.worker.id]
  }
  registry {
    server   = azurerm_container_registry.artifacts.login_server
    identity = azurerm_user_assigned_identity.worker.id
  }
  dynamic "secret" {
    for_each = toset(["database-url", "audit-key"])
    content {
      name                = secret.value
      identity            = azurerm_user_assigned_identity.worker.id
      key_vault_secret_id = "${azurerm_key_vault.runtime.vault_uri}secrets/${secret.value}"
    }
  }
  ingress {
    external_enabled           = false
    target_port                = 8062
    allow_insecure_connections = false
    traffic_weight {
      percentage      = 100
      latest_revision = true
    }
  }
  template {
    min_replicas = 1
    max_replicas = 3
    container {
      name   = "api"
      image  = "${azurerm_container_registry.artifacts.login_server}/tracepilot@${var.release_digest}"
      cpu    = 1
      memory = "2Gi"
      env {
        name        = "TRACE_DB"
        secret_name = "database-url"
      }
      env {
        name        = "AUDIT_KEY"
        secret_name = "audit-key"
      }
      dynamic "env" {
        for_each = { TRACE_AUTH = "oidc", OIDC_ISSUER = var.issuer, OIDC_AUDIENCE = var.audience, OIDC_JWKS = var.jwks_url, AZURE_CLIENT_ID = azurerm_user_assigned_identity.worker.client_id }
        content {
          name  = env.key
          value = env.value
        }
      }
      readiness_probe {
        transport        = "HTTP"
        port             = 8062
        path             = "/readyz"
        initial_delay    = 10
        interval_seconds = 10
      }
    }
  }
}
output "registry" { value = azurerm_container_registry.artifacts.login_server }
output "vault" { value = azurerm_key_vault.runtime.name }
output "identity" { value = azurerm_user_assigned_identity.worker.principal_id }
