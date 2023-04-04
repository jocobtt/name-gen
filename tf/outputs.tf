output "service_name" {
  value       = google_cloud_run_service.gcr_service.name
  description = "Name of the created service"
}


output "service_url" {
    value       = google_cloud_run_service.gcr_service.status[0].url 
    description = "The URL on which the deployed service is available"
}

output "service_name2" {
  value       = google_cloud_run_service.fast-name.name
  description = "Name of the created service"
}


output "service_url2" {
    value       = google_cloud_run_service.fast-name.status[0].url 
    description = "The URL on which the deployed service is available"
}