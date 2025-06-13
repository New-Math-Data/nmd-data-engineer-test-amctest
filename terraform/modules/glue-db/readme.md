This Terraform module creates an AWS Glue Catalog Database for managing metadata for data stored in AWS.

How to Use
```
module "glue_db" {
  source = "./path-to-this-module"

  db_name       = "my-glue-database"
  default_tags  = {
    Environment = "Production"
    Team        = "DataEngineering"
  }
}
```
Inputs:
Name| Description| Type| Required
|--|--|--|--|
db_name| Name of the Glue Catalog Database.|string|Yes
default_tags| Tags for the database (optional).| map| No