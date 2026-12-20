# Python Cybersecurity

Three offline tools for a first review of suspicious email, sign-in activity and file changes. Each tool analyzes a local export and prints JSON. They make no network requests and take no action against accounts or devices.

Run from the **AI Support Lab repository root** with Python 3.11 or later. No package installation is needed.

| Project | Sample command | Expected finding |
| --- | --- | --- |
| [Mail Triage](mail_triage/) | `python -m python_cybersecurity mail` | Two mismatches in a saved message |
| [Sign-in Watch](sign_in_watch/) | `python -m python_cybersecurity signins` | Five accounts with failures and a subsequent matching success |
| [File Burst](file_burst/) | `python -m python_cybersecurity files` | Eight files changed on one host in 14 seconds |

Without a path, each tool uses its bundled synthetic sample. Supply a local file after the command name to analyze your own authorized export. Check the sample field in the JSON. True means the built-in example ran.

## Interpret results

- **review** means an indicator met the configured rule. Compare against expected behavior.
- **high** means the rule found stronger signals. Investigate promptly with original logs and independent evidence.
- An empty alerts list means no rule matched. The tools cannot certify an email or system as safe.

CSV windows include both endpoints. Events are sorted in memory, converted to UTC and grouped by source IP or host. Input order breaks timestamp ties. For each group the output summarizes the whole export, with the earliest peak if counts tie. Use modest, trusted exports. Tune the example thresholds to your normal traffic. Neither timestamps nor log contents are independently authenticated.

## Automation and privacy

By default a successful scan exits with code 0. Add `--fail-on-alert` to return 1 on findings. Input errors return 2. Run the tests with `python -m unittest python_cybersecurity.test_security -v`.

Store real inputs and reports outside the checkout or under the ignored private-traces folder. Results may include hostnames and IP addresses. Never commit private logs or suspicious attachments. Review findings through your incident response process. These are local triage utilities, not a live endpoint protection service.
