variable "db_name" {
    type = string
}

variable "default_tags" {
  type = map(string)
  description = "Default tags to apply to all resources"
}