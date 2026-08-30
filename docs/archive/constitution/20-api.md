# API Constitution

Activate when contracts/interfaces change.

## Objective

Clarify contract semantics and compatibility.

---

## API Shape

Determine:

- internal?
- public?
- admin?
- partner?

Protocol:

- REST
- GraphQL
- gRPC
- webhook
- event contract

---

## Contract Questions

Ask if relevant:

- new endpoint?
- modify existing?
- breaking change?
- backward compatibility required?
- versioning impact?

---

## Request Contract

Clarify:

- required fields
- optional fields
- validation
- payload size limits

---

## Response Contract

Clarify:

- response shape
- synchronous?
- async acknowledgment?
- streaming?

---

## Error Model

Ask:

- validation errors?
- auth failures?
- dependency failures?
- timeout behavior?
- conflict handling?
- rate limiting?

---

## Security

Clarify:

- authentication model
- authorization scope
- abuse controls