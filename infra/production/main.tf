terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 6.27"
    }
  }
}

provider "aws" {
  region = "eu-west-1"
}

# Orders table - replaces SQLite jumia.db in production
resource "aws_dynamodb_table" "orders" {
  name         = "jumia-orders"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "order_id"

  attribute {
    name = "order_id"
    type = "S"
  }
}

# Memory table - replaces SQLite memory.db in production
resource "aws_dynamodb_table" "memory" {
  name         = "jumia-memory"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "session_id"
  range_key    = "created_at"

  attribute {
    name = "session_id"
    type = "S"
  }

  attribute {
    name = "created_at"
    type = "S"
  }
}

resource "aws_dynamodb_table_item" "order_88210" {
  table_name = aws_dynamodb_table.orders.name
  hash_key   = aws_dynamodb_table.orders.hash_key
  item = jsonencode({
    order_id       = {
      S = "JM-88210"
    }
    item           = {
      S = "Phone"
    }
    status         = {
      S = "Out for delivery"
    }
    rider          = {
      S = "Kwame"
    }
    can_reschedule = {
      BOOL = true
    }
    delivery_date  = {
      S = "Monday"
    }
  })
}

resource "aws_dynamodb_table_item" "order_88211" {
  table_name = aws_dynamodb_table.orders.name
  hash_key   = aws_dynamodb_table.orders.hash_key
  item = jsonencode({
    order_id       = {
      S = "JM-88211"
    }
    item           = {
      S = "Shoes"
    }
    status         = {
      S = "Delivered"
    }
    rider          = {
      S = "Ama"
    }
    can_reschedule = {
      BOOL = false
    }
    delivery_date  = {
      S = "yesterday"
    }
  })
}

# Gemini API key safe - value is placeholder, real key set manually in console
# lifecycle ignore_changes prevents Terraform overwriting real key on next apply
resource "aws_ssm_parameter" "google_api_key" {
  name  = "/jumia-order-agent/google-api-key"
  type  = "SecureString"
  value = "REPLACE_ME_IN_CONSOLE"

  lifecycle {
    ignore_changes = [value]
  }
}

output "orders_table" {
  value = aws_dynamodb_table.orders.name
}

output "memory_table" {
  value = aws_dynamodb_table.memory.name
}

output "ssm_parameter" {
  value = aws_ssm_parameter.google_api_key.name
}
