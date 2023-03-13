// https://threedots.tech/post/complete-setup-of-serverless-application/
/*terraform {
  required_version = ">= 0.13"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "< 5.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "< 5.0"
    }
  }
}

provider "google" {
  project = var.project
  region  = var.region
}

provider "google-beta" {
  project     = var.project
  region      = var.region
}
// enable app engine 
resource "google_project_service" "app_engine" {
  service            = "appengine.googleapis.com"
  disable_on_destroy = false
}

// set up app engine 
resource "google_app_engine_application" "app" {
  project     = var.project
  location_id = var.region
  auth_domain = "gmail.com" // check this 
  database_type = "CLOUD_DATASTORE_COMPATIBILITY"
  serving_status = "SERVING"
  dynamic "feature_settings" {
    for_each = var.app_engine_features
    content {
      split_health_checks = feature_settings.value
    }
  }
  depends_on = [google_project_service.app_engine]
}

// set up app engine automatic scaling
resource "google_app_engine_standard_app_version" "appengine" {
  version_id = "v1"
  service    = "default"
  runtime    = "python38"
  entrypoint {
    shell = "gunicorn -b :$PORT main:app"
  }
  env_variables = {
    "GOOGLE_CLOUD_PROJECT" = var.project
  }
  automatic_scaling {
    min_idle_instances = 1
    max_idle_instances = 10
    min_pending_latency = "600s"
    max_pending_latency = "600s"
    min_total_instances = 1
    max_total_instances = 10
    min_pending_requests = 1
    max_pending_requests = 10
    max_concurrent_requests = 10
    min_num_instances = 1
    max_num_instances = 10
  }
  deployment {
    zip {
      source_url = "https://storage.googleapis.com/${var.bucket_name}/${var.object_name}"
    }
  }
  depends_on = ["google_app_engine_application.app"]
}

*/