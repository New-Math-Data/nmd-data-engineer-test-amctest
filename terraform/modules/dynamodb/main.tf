terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

# =============================================================================
# DynamoDB Table for Textract Cache Index
# =============================================================================
resource "aws_dynamodb_table" "cache" {
  name         = var.table_name
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pdf_hash"

  attribute {
    name = "pdf_hash"
    type = "S"
  }

  # TTL for optional cache expiry (not currently used by application)
  ttl {
    attribute_name = "ttl"
    enabled        = true
  }

  # Point-in-time recovery disabled - cache data is recoverable from source
  point_in_time_recovery {
    enabled = false
  }

  tags = merge(
    {
      Name = var.table_name
    },
    var.tags
  )
}
