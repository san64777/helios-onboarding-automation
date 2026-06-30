# Executive Summary

*Written in plain language for a non-technical business owner.*

## The problem

Today, when someone is hired, getting them all the accounts and access they need to do their job
can take days. They sit idle, IT fields one-off requests, and access is granted inconsistently -
sometimes too little, sometimes too much.

## What this does

When a new hire becomes active in our HR system, this automation sets up their accounts and access
across our main tools automatically, so they are **productive on day one, not day five**. It reads
the new hire's role and department, decides what access is standard for that role, sets it up, and
sends a welcome. If anything goes wrong, it opens a support ticket so nothing falls through the
cracks.

## How we keep it safe

We use AI for the part it is good at - reading a role and **suggesting** the right access - but we
never let the AI have the final say. Three guardrails:

1. **The AI suggests; firm rules decide.** A fixed company policy, not the AI, determines what
   access is automatic versus what needs sign-off. The AI cannot grant itself anything outside that
   policy.
2. **A human approves anything sensitive.** Standard access for a role is granted automatically.
   Anything powerful (admin rights) or risky (a combination one person should not hold) is **held
   for a manager's approval** before it is ever set up.
3. **Everything is recorded.** Every decision and action is written to a permanent log: who got what
   access, why, and when. Nothing can be quietly changed after the fact.

## What it improves, and how we would measure it

- **Time to access** - from days to minutes. (Track: average time from hire to fully provisioned.)
- **Consistency and security** - access matches policy every time, with no manual gaps.
  (Track: access errors, and how many sensitive grants went through proper approval.)
- **IT load** - fewer one-off setup tickets per hire.

## The risks, honestly, and how we manage them

The main risk is the AI suggesting the wrong access. We manage it three ways: a human must approve
anything sensitive, the system grants the least access needed by default, and there is a complete
audit trail so any mistake is visible and reversible. If the AI is ever unavailable, the system
falls back to standard role-based access rather than stopping - so onboarding is never blocked.

## What we would need to trust it in production

Connection to the real HR system and the live tools (with properly scoped, least-privilege
access), the policy catalog reviewed and owned by People Ops and Security, and the approval routing
pointed at the right managers. The approach is built so those are configuration, not a rewrite.
