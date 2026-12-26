variable "budget_email" {
  description = "Gets an email when AWS spending passes 80% of the budget, and again when it is forecast to go over."
  type        = string
  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.budget_email))
    error_message = "Enter an email address."
  }
}

variable "monthly_budget" {
  description = "US dollars a month, for the whole AWS account. It warns, but it doesn't stop anything."
  type        = number
  default     = 50
}

variable "name" {
  description = "Prefix for everything this creates."
  type        = string
  default     = "private-ai-appliance"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,30}$", var.name))
    error_message = "Use 3 to 31 lowercase letters, digits and hyphens, starting with a letter."
  }
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "instance_type" {
  description = "Needs an NVIDIA graphics card. The default model needs 24 GB of graphics memory."
  type        = string
  default     = "g6.xlarge"
}

variable "disk_gb" {
  description = "Holds the system, the containers and the model."
  type        = number
  default     = 100
  validation {
    condition     = var.disk_gb >= 80
    error_message = "Use at least 80 GB."
  }
}

variable "chat_model" {
  description = "An Ollama model. Leave empty for the one in appliance/models.env."
  type        = string
  default     = ""
  validation {
    condition     = can(regex("^[A-Za-z0-9._:/-]*$", var.chat_model))
    error_message = "Use an Ollama model name, such as qwen3.6:27b."
  }
}

variable "stop_at" {
  description = "When the machine is stopped every day, as hour:minute."
  type        = string
  default     = "20:00"
  validation {
    condition     = can(regex("^([01][0-9]|2[0-3]):[0-5][0-9]$", var.stop_at))
    error_message = "Use a time such as 20:00."
  }
}

variable "timezone" {
  description = "Time zone for stop_at."
  type        = string
  default     = "America/New_York"
}

variable "repository" {
  description = "Public GitHub repository with the demo."
  type        = string
  default     = "https://github.com/pkwdenterprise/demo.git"
  validation {
    condition     = can(regex("^https://github\\.com/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$", var.repository))
    error_message = "Use an https://github.com/ address."
  }
}

variable "revision" {
  description = "Branch, tag or commit to run."
  type        = string
  default     = "main"
  validation {
    condition     = can(regex("^[A-Za-z0-9][A-Za-z0-9._/-]*$", var.revision))
    error_message = "Use a branch, tag or commit."
  }
}

variable "servicenow_url" {
  description = "Your ServiceNow developer instance. Leave empty to use the simulated one."
  type        = string
  default     = ""
  validation {
    condition     = can(regex("^(https://[a-z0-9-]+\\.service-now\\.com)?$", var.servicenow_url))
    error_message = "Use an address such as https://dev123456.service-now.com."
  }
}

variable "servicenow_username" {
  description = "The account the appliance uses there. Its password goes in Parameter Store, not here. See the README."
  type        = string
  default     = ""
  validation {
    condition     = can(regex("^[A-Za-z0-9._@-]*$", var.servicenow_username))
    error_message = "Use letters, digits, dots, hyphens, underscores and @."
  }
}
