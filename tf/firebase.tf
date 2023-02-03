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

resource "google_project_service" "firebase" {
  provider = google-beta

  service            = "firebase.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_iam_member" "service_account_firebase_admin" {
  provider = google-beta

  project = var.project
  role    = "roles/firebase.admin"
  member  = "serviceAccount:${google_project_service_account.service_account.email}"
}

resource "google_firebase_project" "default" {
  provider = google-beta

  depends_on = [
    google_project_service.firebase,
    google_project_iam_member.service_account_firebase_admin,
  ]
}

resource "google_firebase_project_location" "default" {
  provider = google-beta

  location_id = var.firebase_location

  depends_on = [
    google_firebase_project.default,
  ]
}

resource "google_firebase_web_app" "wild_workouts" {
  provider     = google-beta
  display_name = var.app_name

  depends_on = [google_firebase_project.default]
}
*/