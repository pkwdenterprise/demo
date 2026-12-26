terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

# Uses whichever AWS sign-in is active in your terminal. Never put keys in these files.
provider "aws" {
  region = var.region
  default_tags {
    tags = { Project = var.name }
  }
}
