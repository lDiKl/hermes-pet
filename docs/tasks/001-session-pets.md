# 001. Separate pet for each Hermes conversation in WSL

The Windows client stays running without visible windows when there are no
conversations. Each "profile, conversation ID" pair maps to one pet. Two
terminals of one conversation share the pet. Two conversations of one profile
are distinguished by the label under the character, repeated next to the
question. The resume command uses the profile and the full ID.

Checks: discovery of already-open CLI after restart, two questions independent
of each other, closing one conversation, empty desktop when the last one
closes, label preserved for the remaining pet. Process exit and lack of
activity carry different meanings.

Done on December 6, 2026. On OMEN-MAX, two previously open default
conversations were discovered after a restart. A transient third CLI appeared
before the message was sent to the model. Two test queries into different
conversations produced two visible Windows bubbles; closing the test client
returned to the original pair. Verified the dev profile with two terminals of
one conversation and dispatcher transitions 2 → 1 → 0 → 1. Question events
were fed into the broker for the test.