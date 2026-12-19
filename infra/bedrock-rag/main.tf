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

data "aws_caller_identity" "current" {}

# S3 bucket for policy documents - source for Knowledge Base
resource "aws_s3_bucket" "policies" {
  bucket        = "jumia-order-agent-policies-${data.aws_caller_identity.current.account_id}"
  force_destroy = true
}

resource "aws_s3_object" "delivery" {
  bucket = aws_s3_bucket.policies.id
  key    = "policies/delivery.txt"
  source = "${path.module}/../../docs/policies/delivery.txt"
  etag   = filemd5("${path.module}/../../docs/policies/delivery.txt")
}

resource "aws_s3_object" "returns" {
  bucket = aws_s3_bucket.policies.id
  key    = "policies/returns.txt"
  source = "${path.module}/../../docs/policies/returns.txt"
  etag   = filemd5("${path.module}/../../docs/policies/returns.txt")
}

resource "aws_s3_object" "warranty" {
  bucket = aws_s3_bucket.policies.id
  key    = "policies/warranty.txt"
  source = "${path.module}/../../docs/policies/warranty.txt"
  etag   = filemd5("${path.module}/../../docs/policies/warranty.txt")
}

# S3 Vectors - cheap vector store, no idle hourly charge. NOT OpenSearch.
resource "aws_s3vectors_vector_bucket" "kb" {
  vector_bucket_name = "jumia-order-agent-vectors-${data.aws_caller_identity.current.account_id}"
}

resource "aws_s3vectors_index" "kb" {
  index_name         = "jumia-policy-index"
  vector_bucket_name = aws_s3vectors_vector_bucket.kb.vector_bucket_name
  data_type          = "float32"
  dimension          = 1024
  distance_metric    = "cosine"

  metadata_configuration {
    non_filterable_metadata_keys = ["AMAZON_BEDROCK_TEXT", "AMAZON_BEDROCK_METADATA"]
  }
}

# IAM role Bedrock uses to read S3, write vectors, invoke Titan
resource "aws_iam_role" "kb" {
  name = "jumia-order-agent-kb-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "bedrock.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = {
        StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id }
      }
    }]
  })
}

resource "aws_iam_role_policy" "kb" {
  name = "jumia-order-agent-kb-policy"
  role = aws_iam_role.kb.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:ListBucket"]
        Resource = [aws_s3_bucket.policies.arn, "${aws_s3_bucket.policies.arn}/*"]
      },
      {
        Effect = "Allow"
        Action = [
          "s3vectors:PutVectors", "s3vectors:GetVectors", "s3vectors:DeleteVectors",
          "s3vectors:QueryVectors", "s3vectors:GetIndex", "s3vectors:ListVectors"
        ]
        Resource = [aws_s3vectors_vector_bucket.kb.vector_bucket_arn, aws_s3vectors_index.kb.index_arn]
      },
      {
        Effect   = "Allow"
        Action   = ["bedrock:InvokeModel"]
        Resource = ["arn:aws:bedrock:eu-west-1::foundation-model/amazon.titan-embed-text-v2:0"]
      },
      {
        Effect = "Allow"
        Action = [
          "aws-marketplace:Subscribe",
          "aws-marketplace:Unsubscribe",
          "aws-marketplace:ViewSubscriptions"
        ]
        Resource = ["*"]
      }
    ]
  })
}

resource "aws_bedrockagent_knowledge_base" "jumia" {
  name     = "jumia-order-agent-kb"
  role_arn = aws_iam_role.kb.arn

  knowledge_base_configuration {
    type = "VECTOR"
    vector_knowledge_base_configuration {
      embedding_model_arn = "arn:aws:bedrock:eu-west-1::foundation-model/amazon.titan-embed-text-v2:0"
    }
  }

  storage_configuration {
    type = "S3_VECTORS"
    s3_vectors_configuration {
      index_arn = aws_s3vectors_index.kb.index_arn
    }
  }

  depends_on = [aws_iam_role_policy.kb]
}

resource "aws_bedrockagent_data_source" "policies" {
  knowledge_base_id = aws_bedrockagent_knowledge_base.jumia.id
  name              = "jumia-policies-s3"
  data_source_configuration {
    type = "S3"
    s3_configuration {
      bucket_arn = aws_s3_bucket.policies.arn
    }
  }
}

output "knowledge_base_id" {
  value = aws_bedrockagent_knowledge_base.jumia.id
}

output "data_source_id" {
  value = aws_bedrockagent_data_source.policies.data_source_id
}

output "policy_bucket" {
  value = aws_s3_bucket.policies.bucket
}
