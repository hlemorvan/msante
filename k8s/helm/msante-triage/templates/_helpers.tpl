{{- define "msante-triage.gateway" -}}
{{ .Release.Name }}-gateway
{{- end -}}

{{- define "msante-triage.agents" -}}
{{ .Release.Name }}-agents
{{- end -}}

{{- define "msante-triage.patientRecord" -}}
{{ .Release.Name }}-patient-record
{{- end -}}
