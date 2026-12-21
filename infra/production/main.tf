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
    order_id = {
      S = "JM-88210"
    }
    item = {
      S = "Phone"
    }
    status = {
      S = "Out for delivery"
    }
    rider = {
      S = "Kwame"
    }
    can_reschedule = {
      BOOL = true
    }
    delivery_date = {
      S = "Monday"
    }
  })
}

resource "aws_dynamodb_table_item" "order_88211" {
  table_name = aws_dynamodb_table.orders.name
  hash_key   = aws_dynamodb_table.orders.hash_key
  item = jsonencode({
    order_id = {
      S = "JM-88211"
    }
    item = {
      S = "Shoes"
    }
    status = {
      S = "Delivered"
    }
    rider = {
      S = "Ama"
    }
    can_reschedule = {
      BOOL = false
    }
    delivery_date = {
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

# Phase 4 Step 2c - Lambda, API Gateway, S3 frontend

resource "aws_iam_role" "lambda_role" {
  name = "jumia-order-agent-lambda-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "lambda.amazonaws.com"
      }
    }]
  })
}

resource "aws_iam_role_policy" "lambda_policy" {
  name = "jumia-order-agent-lambda-policy"
  role = aws_iam_role.lambda_role.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:UpdateItem",
          "dynamodb:PutItem"
        ]
        Resource = [
          aws_dynamodb_table.orders.arn,
          aws_dynamodb_table.memory.arn
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "ssm:GetParameter"
        ]
        Resource = aws_ssm_parameter.google_api_key.arn
      },
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:*:*:*"
      }
    ]
  })
}

resource "aws_s3_bucket" "lambda_code" {
  bucket = "jumia-order-agent-lambda-code-atapoayiish"
}

resource "aws_s3_object" "lambda_zip" {
  bucket = aws_s3_bucket.lambda_code.id
  key    = "lambda.zip"
  source = "${path.module}/../../build/lambda.zip"
  etag   = filemd5("${path.module}/../../build/lambda.zip")
}

resource "aws_lambda_function" "agent" {
  function_name    = "jumia-order-agent"
  role             = aws_iam_role.lambda_role.arn
  handler          = "app.lambda_handler.handler.lambda_handler"
  runtime          = "python3.12"
  s3_bucket        = aws_s3_bucket.lambda_code.id
  s3_key           = aws_s3_object.lambda_zip.key
  source_code_hash = filebase64sha256("${path.module}/../../build/lambda.zip")
  timeout          = 60
  memory_size      = 512
  environment {
    variables = {
      ORDERS_TABLE  = aws_dynamodb_table.orders.name
      SSM_PARAMETER = aws_ssm_parameter.google_api_key.name
    }
  }
}

resource "aws_apigatewayv2_api" "http_api" {
  name          = "jumia-order-agent-api"
  protocol_type = "HTTP"
  cors_configuration {
    allow_origins = ["http://jumia-order-agent-frontend-atapoayiish.s3-website-eu-west-1.amazonaws.com"]
    allow_methods = ["POST", "OPTIONS"]
    allow_headers = ["content-type"]
  }
}

resource "aws_apigatewayv2_integration" "lambda_integration" {
  api_id                 = aws_apigatewayv2_api.http_api.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.agent.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "chat_route" {
  api_id    = aws_apigatewayv2_api.http_api.id
  route_key = "POST /chat"
  target    = "integrations/${aws_apigatewayv2_integration.lambda_integration.id}"
}

resource "aws_apigatewayv2_stage" "default_stage" {
  api_id      = aws_apigatewayv2_api.http_api.id
  name        = "$default"
  auto_deploy = true
  default_route_settings {
    throttling_burst_limit = 10
    throttling_rate_limit  = 5
  }
}

resource "aws_lambda_permission" "api_gateway" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.agent.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.http_api.execution_arn}/*/*"
}

resource "aws_s3_bucket" "frontend" {
  bucket = "jumia-order-agent-frontend-atapoayiish"
}

resource "aws_s3_bucket_website_configuration" "frontend" {
  bucket = aws_s3_bucket.frontend.id
  index_document {
    suffix = "index.html"
  }
}

resource "aws_s3_bucket_public_access_block" "frontend" {
  bucket                  = aws_s3_bucket.frontend.id
  block_public_acls       = false
  block_public_policy     = false
  ignore_public_acls      = false
  restrict_public_buckets = false
}

resource "aws_s3_bucket_policy" "frontend" {
  bucket     = aws_s3_bucket.frontend.id
  depends_on = [aws_s3_bucket_public_access_block.frontend]
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "PublicReadGetObject"
      Effect    = "Allow"
      Principal = "*"
      Action    = "s3:GetObject"
      Resource  = "${aws_s3_bucket.frontend.arn}/*"
    }]
  })
}

resource "aws_s3_object" "index_html" {
  bucket       = aws_s3_bucket.frontend.id
  key          = "index.html"
  source       = "${path.module}/../../frontend/index.html"
  content_type = "text/html"
  etag         = filemd5("${path.module}/../../frontend/index.html")
}

output "api_url" {
  value = "${aws_apigatewayv2_api.http_api.api_endpoint}/chat"
}

output "frontend_url" {
  value = "http://${aws_s3_bucket_website_configuration.frontend.website_endpoint}"
}

output "lambda_name" {
  value = aws_lambda_function.agent.function_name
}

