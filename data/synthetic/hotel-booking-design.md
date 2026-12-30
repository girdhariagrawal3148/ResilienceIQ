# Hotel booking demonstration

This synthetic example uses batches of reservations. Each confirmed reservation counts once. Payment requests must be checked against the simulated ledger before resubmission.

Steps: Availability, Payment, Confirmation
Critical steps: Payment, Confirmation
Max retries: 2
SLA: 3 minutes
Target: 60
Warning threshold: 65%
Loss INR: 6000
Recovery: Check the reservation and payment references before retrying. Escalate an uncertain charge to the client.

The figures above are example client settings. The simulation does not place a booking or issue a charge.
