This creates a Glue Table within a specified Glue Catalog Database. It is designed to define metadata for external tables stored in Amazon S3.

How to Use
```
module "glue_table" {
  source = "./path-to-this-module"

  db_name           = "my-glue-database"
  table_name        = "my-table"
  glue_table_bucket = "my-s3-bucket"
  glue_table_path   = "path/to/data"
  table_columns = [
    {
      name = "column1"
      type = "string"
    },
    {
      name = "column2"
      type = "int"
    }
  ]
}
```
inputs:
Name|Description|Type |Required
|--|--|--|--|
db_name|Name of the Glue Catalog Database where the table resides.|string|Yes
table_name|Name of the Glue Catalog Table.|string|Yes
glue_table_bucket|Name of the S3 bucket containing the table’s data.|string|Yes
glue_table_path|Path within the S3 bucket to the table’s data.|string|Yes
table_columns|List of columns, including name and type for each.|list(map)|Yes