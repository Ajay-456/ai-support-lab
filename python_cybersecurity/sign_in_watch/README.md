# Sign-in Watch

Review a local sign-in export for patterns consistent with password spraying. From the repository root run

```sh
python -m python_cybersecurity signins python_cybersecurity/sign_in_watch/sample.csv --threshold 5 --seconds 600
```

Use the exact header `time,source_ip,account,result`. Supply ISO timestamps with a timezone, IPv4 or IPv6 addresses, stable account IDs and either failure or success. Account IDs are case sensitive. Normalize aliases before export.

The default rule looks for failed attempts against at least five distinct accounts from one address in ten minutes. Priority rises if a previously affected account succeeds from that address while the threshold remains met. The output counts successful events, not unique successful accounts. Account names are omitted.

A shared office address, VPN or a faulty app can trigger a finding. A distributed attack may go undetected. Check the identity provider's device and MFA records before taking action. The tool does not examine passwords or establish that the same password was used.

Background reading: [Microsoft Defender investigation guidance](https://learn.microsoft.com/defender-xdr/alert-classification-password-spray-attack).
