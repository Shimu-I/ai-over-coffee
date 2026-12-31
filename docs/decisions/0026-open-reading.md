# 0026 Anyone can read the notebook; only the owner can change it

- Status: accepted (changes 0021)
- Date: 2026-12-31
- Decided by: you wanted to open it from any device or account, because the news is knowledge and not a secret

## Context
The page showed nothing without the key from the email, although it holds only public news.

## Decision
- Papers, PDFs, questions and the health check are open to anyone, without an account.
- The owner's marks and answers, and everything that writes, still need the key.
- A visitor's marks and answers stay on their own device. If that device later opens the page with the key, they are saved
  to the notebook.

## Consequences
- The notebook's address can be shared freely. The email still should not be forwarded, because its button holds the key.
- An existing notebook needs `notebook/schema.sql` run again.
