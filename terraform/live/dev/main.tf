terraform {
  required_version = ">= 1.10.0"

  # ⚠️  New account? Create this bucket manually before running `terraform init`.
  backend "s3" {
    bucket       = "nmd-bluetail-poc-state-bucket"
    key          = "poc/terraform.tfstate"
    region       = "us-east-1"
    profile      = "BlueTail"
    use_lockfile = true
    encrypt      = true
  }

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region  = var.aws_region
  profile = var.aws_profile
  default_tags {
    tags = var.tags
  }
}

locals {
  name = "bluetail"
}

# =============================================================================
# S3 Buckets
# =============================================================================
module "s3" {
  source      = "../../modules/s3"
  bucket_name = var.s3_bucket_name
}

module "s3_local_testing" {
  source      = "../../modules/s3"
  bucket_name = var.s3_local_testing_bucket_name
}

# =============================================================================
# DynamoDB — Textract Cache Index
# =============================================================================
module "dynamodb" {
  source     = "../../modules/dynamodb"
  table_name = "${local.name}-textract-cache"
}

# =============================================================================
# SQS — Job Progress Tracking
# =============================================================================
module "sqs" {
  source = "../../modules/sqs"
  name   = local.name
}

# =============================================================================
# Lambda — All Processing Functions
# =============================================================================
module "lambda" {
  source     = "../../modules/lambda"
  name       = local.name
  tags       = var.tags
  aws_region = var.aws_region

  s3_bucket_arn = module.s3.bucket_arn

  # Pipeline tuning
  split_batches_max_concurrency_cap = var.split_batches_max_concurrency_cap
  extraction_profile                = var.extraction_profile

  # Textract settings
  textract_features         = var.textract_features
  textract_cache_version    = var.textract_cache_version
  textract_cache_table_arn  = module.dynamodb.table_arn
  textract_cache_table_name = module.dynamodb.table_name

  # Validation
  validation_confidence_threshold = var.validation_confidence_threshold

  # Progress tracking
  progress_queue_url = module.sqs.queue_url
  progress_queue_arn = module.sqs.queue_arn
}

# =============================================================================
# Step Functions — Pipeline Orchestration
# =============================================================================
module "step_functions" {
  source = "../../modules/step-functions"
  name   = local.name

  preprocess_lambda_arn      = module.lambda.function_arn
  classify_report_lambda_arn = module.lambda.classify_report_arn
  run_textract_lambda_arn    = module.lambda.run_textract_arn

  build_manifest_lambda_arn    = module.lambda.build_manifest_arn
  split_batches_lambda_arn     = module.lambda.split_batches_arn
  aggregate_results_lambda_arn = module.lambda.aggregate_results_arn
  process_document_lambda_arn  = module.lambda.process_document_arn

  super_batch_size = var.super_batch_size

  progress_queue_url = module.sqs.queue_url
  progress_queue_arn = module.sqs.queue_arn
}

# =============================================================================
# EventBridge — S3 Upload Trigger
# =============================================================================
module "eventbridge" {
  source = "../../modules/eventbridge"
  name   = local.name

  source_bucket_name = module.s3.bucket_name
  source_bucket_arn  = module.s3.bucket_arn
  state_machine_arn  = module.step_functions.state_machine_arn
}
