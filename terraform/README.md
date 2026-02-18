# Terraform — Deploying BlueTail

Step-by-step guide for deploying the BlueTail pipeline infrastructure to a new AWS account.

## Prerequisites

- **Terraform** >= 1.10.0
- **AWS CLI** configured with a named profile (e.g. `BlueTail`)
- **uv** and **make** (for building Lambda artifacts — see root `Makefile`)
- **Bedrock model access** enabled in your AWS account (see Step 4 below)

## Important Note

NMD used a terraform variable file called `dev.tfvars` that is not committed to source control by convention.

The default file name for this is `terraform.tfvars` and this functions similar to a `.env` file allowing you to
specify variable values at runtime that may override defaults.

You will need to create your `terraform.tfvars` or `dev.tfvars` -- file names are just preference although a `terraform.tfvars` will
get read automatically on deployment if no specific `*.tfvars` file is indicated when running `terraform apply`

## Directory Layout

```
terraform/
├── live/dev/              # Environment configuration (you edit these)
│   ├── main.tf            # Backend config — the one hardcoded thing
│   ├── dev.tfvars         # All tunable settings ("knobs" file)
│   ├── variables.tf       # Variable definitions with defaults
│   └── outputs.tf         # Values printed after deploy
└── modules/               # Reusable modules (don't need to touch)
    ├── s3/
    ├── lambda/
    ├── step-functions/
    ├── eventbridge/
    ├── sqs/
    └── dynamodb/
```

For a first-time deploy you only need to edit two files:

1. `live/dev/main.tf` — the S3 backend block
2. `live/dev/dev.tfvars` — everything else

## First-Time Setup

### Step 1: Create the Terraform State Bucket

Terraform needs an S3 bucket to store its state file. Create one manually
before running any Terraform commands. Pick a globally unique name.

The state bucket will track the AWS resources deployed via terraform and is very important.

Generally the state bucket will live in the same account you are deploying to, although some companies have a dedicated account for storing state.

```bash
aws s3api create-bucket \
  --bucket YOUR-STATE-BUCKET-NAME \
  --region us-east-1 \
  --profile YOUR_PROFILE

aws s3api put-bucket-versioning \
  --bucket YOUR-STATE-BUCKET-NAME \
  --versioning-configuration Status=Enabled \
  --profile YOUR_PROFILE

aws s3api put-bucket-encryption \
  --bucket YOUR-STATE-BUCKET-NAME \
  --server-side-encryption-configuration \
    '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}' \
  --profile YOUR_PROFILE
```

> If your region is **not** `us-east-1`, add
> `--create-bucket-configuration LocationConstraint=YOUR_REGION` to the
> `create-bucket` command.

### Step 2: Update the Backend Block

Edit `live/dev/main.tf` — only the `backend "s3"` block needs to change:

```hcl
backend "s3" {
  bucket       = "YOUR-STATE-BUCKET-NAME"   # ← from Step 1
  key          = "poc/terraform.tfstate"     # potentially change the `poc` prefix to something relevant
  region       = "us-east-1"                 # ← region of state bucket
  profile      = "YOUR_PROFILE"             # ← your AWS CLI profile
  use_lockfile = true
  encrypt      = true
}
```

| Value     | What to set                                          |
|-----------|------------------------------------------------------|
| `bucket`  | The S3 bucket you created in Step 1                  |
| `region`  | Region of the state bucket (can differ from deploy region) |
| `profile` | Your AWS CLI profile name                            |

### Step 3: Customize `dev.tfvars` or `terraform.tfvars`

Here is an example of what this file might look like

```
# =============================================================================
# Account / Provider
# =============================================================================
aws_region  = "us-west-2"
aws_profile = "BlueTail"

tags = {
  application = "bluetail-poc"
  created-by  = "nmd"
  environment = "dev"
  managed-by  = "terraform"
}

# =============================================================================
# S3 Buckets — change these when deploying to a new account
# =============================================================================
s3_bucket_name               = "nmd-bluetail-poc-bucket"
s3_local_testing_bucket_name = "nmd-bluetail-local-testing"
```

Open `live/dev/dev.tfvars`. This is the single file that controls all
configuration. Walk through each section:

**Account / Provider** — must change:

| Variable      | What to set                            |
|---------------|----------------------------------------|
| `aws_region`  | Region to deploy resources into        |
| `aws_profile` | Your AWS CLI profile name              |
| `tags`        | Update tags to reflect the deployment  |

The current tags are:

```
tags = {
  application = "bluetail-poc"
  created-by  = "nmd"
  environment = "dev"
  managed-by  = "terraform"
}
```

These get propagated to all Terraform deployed resources by default.

`application`, `created-by`, and `environment` will likely need to be updated

**S3 Buckets** — must change (names must be globally unique):

| Variable                       | What to set                              |
|--------------------------------|------------------------------------------|
| `s3_bucket_name`               | Primary pipeline bucket (input/output)   |
| `s3_local_testing_bucket_name` | Bucket for local Docker-based testing    |

**Pipeline Tuning** — defaults are fine for first deploy:

| Variable                          | Default | Purpose                                  |
|-----------------------------------|---------|------------------------------------------|
| `split_batches_max_concurrency_cap` | 50    | Max parallel Lambda invocations per job  |
| `super_batch_size`                | 15      | Pages per batch in parallel processing   |

**Extraction / Textract / Validation** — defaults are fine for first deploy:

| Variable                          | Default            | Purpose                                |
|-----------------------------------|--------------------|----------------------------------------|
| `extraction_profile`              | `default`          | Profile from `config/extraction_profiles.yaml`, determines extraction settings on report |
| `textract_features`               | `TABLES,FORMS,LAYOUT` | Textract analysis features          |
| `textract_cache_version`          | `1`                | Bump to invalidate Textract cache      |
| `validation_confidence_threshold` | `0.6`              | Extraction confidence threshold (0-1)  |

### Step 4: Enable Bedrock Model Access

There might be a requirement to enable access to certain models, although AWS has updated
how this works. Just a warning in case you get Bedrock access errors

Models referenced in the codebase:

| Used by            | Model                                             |
|--------------------|---------------------------------------------------|
| classify_report    | `us.anthropic.claude-haiku-4-5-*` (cross-region inference profile) |
| process_document   | `us.anthropic.claude-sonnet-4-5-*` (default profile) |
| process_document   | `amazon.nova-*` (optional, via extraction profiles)  |

### Step 5: Build and Deploy

From the project root:

```bash
# Install dependencies and tools (first time only)
make init

# Initialize Terraform (first time only)
terraform -chdir=terraform/live/dev init

# Build Lambda artifacts and deploy
make deploy-dev
```

`make deploy-dev` runs `make build-lambda-artifacts` then
`terraform apply -var-file=dev.tfvars` automatically.

Review the plan Terraform shows and type `yes` to confirm.

### Step 6: Verify

After a successful deploy, check the outputs:

```bash
terraform -chdir=terraform/live/dev output
```

You should see the S3 bucket name, Step Functions ARN, SQS queue URL, etc.

Test the pipeline by uploading a PDF:

```bash
aws s3 cp report.pdf \
  s3://YOUR-BUCKET/{client_id}/{job_id}/input/report.pdf \
  --profile YOUR_PROFILE
```

Monitor progress in the **AWS Step Functions console**.

## What Gets Deployed

| Module         | Resources created                                       |
|----------------|---------------------------------------------------------|
| **s3**         | 2 S3 buckets (pipeline + local testing)                 |
| **dynamodb**   | 1 DynamoDB table (Textract cache index)                 |
| **sqs**        | 1 FIFO queue + 1 dead-letter queue (job progress)       |
| **lambda**     | 7 Lambda functions + 1 shared layer                     |
| **step-functions** | 1 state machine (pipeline orchestration)            |
| **eventbridge** | 1 rule (S3 upload trigger) + 1 dead-letter queue       |

## Teardown

```bash
terraform -chdir=terraform/live/dev destroy -var-file=dev.tfvars
```

This destroys all resources. The S3 buckets use `force_destroy = true` so
they will be deleted even if they contain objects. The state bucket (created
in Step 1) is **not** managed by Terraform and must be deleted manually if
no longer needed.
