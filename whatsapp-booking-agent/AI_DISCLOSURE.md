# AI disclosure

I designed this project and decided what it should do: the use case (WhatsApp booking for small service businesses, based on my earlier prototypes with n8n, Botpress and the Anthropic API), the tools the assistant can use, and the safety rules.

I wrote the code with the help of Claude, an AI assistant. I reviewed and tested it, and I can explain how every part works (see [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md)).

The automated tests check the important behaviour: availability rules, double-booking protection, customers only being able to cancel their own bookings, the agent loop, and Twilio signature verification.
