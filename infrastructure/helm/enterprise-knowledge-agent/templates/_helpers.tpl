{{/* vim: set filetype=helm: */}}
{{- /*
Standard labels for all objects so kustomize/manual kubectl can select them.
*/ -}}
{{- define "enterprise-knowledge-agent.labels" -}}
app.kubernetes.io/name: enterprise-knowledge-agent
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
amp: enterprise-knowledge-agent
{{- end -}}

{{/*
Fully-qualified image name with registry prefix (if any).
*/}}
{{- define "enterprise-knowledge-agent.image" -}}
{{- if .registry -}}
{{ .registry }}/{{ .repository }}:{{ .tag }}
{{- else -}}
{{ .repository }}:{{ .tag }}
{{- end -}}
{{- end -}}

{{/*
Return the GCP region of the cluster (for workload identity).
*/}}
{{- define "enterprise-knowledge-agent.region" -}}
{{- .Values.global.region | default "us-central1" -}}
{{- end -}}
