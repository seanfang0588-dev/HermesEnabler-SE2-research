# Research security review scope

This fork is for offline source research only. No Apple Watch connection,
installation, signing, device write probes, or live private-framework calls are
authorized by this repository. Offline fixture results do not establish watchOS
permission, an entitlement bypass, or always-on display support.

For the query-diagnostic change in BQCore.m, independently examine:

- A missing token versus a consumer that was not called versus a negative result
  from a consumer that really ran. In particular, legacy -5 is an application
  sentinel unless consume_called=YES and consume_result=-5.
- Empty token pointers, missing function pointers, handle zero, stale errno, and
  a negative result without errno. Do not infer an EPERM denial from absent data.
- Whether flags_applied means the local setter ran, without claiming the daemon
  honored the flags. Keep configured/query flags separate from historical log
  evidence that never recorded flags.
- Token confidentiality, query cleanup, unchanged route/flag selection, and
  preservation of legacy return values.
- Whether tests exercise the production query function with isolated substitutes
  and whether any private API or device behavior remains unverified.

Report independent security issues as well. Public SE2 logs and reports have
limited provenance and sanitized identifiers; other model/build successes or
failures must not be presented as SE2/watchOS 26.6.1 measurements.
