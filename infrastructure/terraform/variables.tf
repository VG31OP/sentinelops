variable "environment" {
  description = "Deployment environment name"
  type        = string
  default     = "staging"
}

variable "instance_region" {
  description = "AWS region for the Control Plane VM"
  type        = string
  default     = "us-east-1"
}

variable "instance_type" {
  description = "EC2 instance type for single-VM Control Plane"
  type        = string
  default     = "t3.small"
}

variable "ssh_cidr" {
  description = "CIDR block allowed to SSH to the Control Plane VM"
  type        = string
  default     = "10.0.0.0/8"
}
