# File Burst

Look for rapid file changes that merit ransomware investigation. From the repository root run

```sh
python -m python_cybersecurity files python_cybersecurity/file_burst/sample.csv --threshold 8 --seconds 60
```

Use the exact header `time,host,file_id,action`. Supply ISO timestamps with a timezone, host IDs, stable case-sensitive file IDs and one of write, rename, delete or read. Keep the same ID across renames. Read events do not count.

The default rule flags eight distinct changed files on one host within a minute. A qualifying window containing both rename and delete events raises priority. Event counts at peak include repeated changes. High priority can come from a separate qualifying window from the peak.

Backup, sync, deployment and bulk editing can cause the same pattern. Compare the period with scheduled jobs, process history and endpoint alerts. The tool reads only exported events. It neither inspects file contents nor confirms encryption.

Background reading: [MITRE ATT&CK detection strategy DET0215](https://attack.mitre.org/detectionstrategies/DET0215/).
