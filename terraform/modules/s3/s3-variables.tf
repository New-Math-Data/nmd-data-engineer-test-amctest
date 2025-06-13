variable "app_name" {}
variable "env" {}

variable "default_tags" {
  type = map(string)
  description = "Default tags to apply to all resources"
}