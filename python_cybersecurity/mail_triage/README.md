# Mail Triage

Inspect a saved RFC 5322 email up to 5 MiB. From the repository root run

```sh
python -m python_cybersecurity mail python_cybersecurity/mail_triage/sample.eml
```

The sample raises link_label_mismatch because its visible URL names a different host than its HTML target. Its Reply-To domain also differs from the sender domain.

The parser compares exact hosts for HTTP(S) anchor labels written as full URLs. It also checks selected attachment suffixes, sender ambiguity, IP literals, embedded usernames, internationalized domain markers and some malformed content. It does not open links, render HTML, verify email authentication or scan attachment contents.

Mailing services may legitimately use tracking links or different reply domains. Check with the sender through an independent channel and report suspicious mail through your organization's approved system. A message with no findings can still be harmful.

Background reading: [CISA phishing tip sheet](https://www.cisa.gov/sites/default/files/2024-09/Secure-Our-World-Phishing-Tip-Sheet.pdf).
