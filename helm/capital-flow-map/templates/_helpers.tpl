{{/*
Expand the name of the chart.
*/}}
{{- define "capital-flow-map.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Create a default fully qualified app name.
*/}}
{{- define "capital-flow-map.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{/*
Create chart name and version as used by the chart label.
*/}}
{{- define "capital-flow-map.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Common labels.
*/}}
{{- define "capital-flow-map.labels" -}}
helm.sh/chart: {{ include "capital-flow-map.chart" . }}
{{ include "capital-flow-map.selectorLabels" . }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{/*
Selector labels.
*/}}
{{- define "capital-flow-map.selectorLabels" -}}
app.kubernetes.io/name: {{ include "capital-flow-map.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
Create the name of the service account to use.
*/}}
{{- define "capital-flow-map.serviceAccountName" -}}
{{- if .Values.serviceAccount.create }}
{{- default (include "capital-flow-map.fullname" .) .Values.serviceAccount.name }}
{{- else }}
{{- default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}

{{/*
Data refresh image settings with fallback to the web image.
*/}}
{{- define "capital-flow-map.dataRefreshImage" -}}
{{- $repository := default .Values.image.repository .Values.dataRefresh.image.repository -}}
{{- $tag := default .Values.image.tag .Values.dataRefresh.image.tag -}}
{{- printf "%s:%s" $repository $tag -}}
{{- end }}
