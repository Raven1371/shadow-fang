# Future Input Contracts

Future PCAP, PCAPNG, Suricata EVE JSON, and Suricata rule-metadata adapters must
stream bounded content, preserve and hash originals, record parser and rule
versions, retain independent source identity across analytical perspectives,
and produce incremental Core-normalized events. They must not decrypt traffic
without explicitly supplied keys, recover credentials, execute input, or
perform automatic response or firewall deployment.

