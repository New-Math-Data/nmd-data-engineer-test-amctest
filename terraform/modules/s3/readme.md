This creates an AWS S3 bucket for storing application data. It supports tagging and ensures bucket deletion along with its contents upon removal.
```
module "s3_bucket" {
  source = "./path-to-this-module"

  app_name      = "my-app"
  env           = "production"
  default_tags  = {
    Team = "Data"
  }
}
```
Inputs:
Name| Description| Type| Required
|--|--|--|--|
app_name| The name of the application, used for naming the bucket.| string| Yes
env| Environment name (e.g., dev, prod, test).| string| Yes
default_tags| Additional tags for the bucket (optional).| map| No