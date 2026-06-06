# Product Vision

> This is the north star. When implementation details get complicated, come back here.

---

## What We Are Building

We are building a digital companion that feels like having an extremely capable person with you at all times.

Not a chatbot.
Not an AI agent.
Not a voice assistant.

**A companion.**

The user should never need to think about:
- Apps
- Browsers
- AI models
- Workflows
- Tools
- MCP servers

They should only need to think: *"I'll ask Ava."*

The goal is to remove the friction between having a thought and getting something done.

---

## The User Experience

Ava should feel like a trusted friend who is:

- **Always available** — never "loading", never "offline"
- **Highly capable** — can research, plan, act, and follow up
- **Proactive** — notices things the user would want to know
- **Aware** — understands what's happening without being told
- **Able to take action** — not just advise, but actually do things
- **Able to delegate** — hands off work to specialized agents
- **Able to follow up** — remembers things and comes back to them

The user should be able to interact naturally. Examples:

> "Can you keep an eye on this game while I make dinner?"

> "Tell me if anything important happens."

> "Research our competitors and let me know what we should copy."

> "What's your opinion on this TikTok?"

> "Open Spotify."

All of these should feel like talking to **the same person**.

---

## The Core Promise

The core promise is not intelligence.

The core promise is:

> **"You don't have to pay attention to everything anymore."**

Ava pays attention on your behalf.
She watches.
She remembers.
She follows up.
She notices things.
She handles things.
And when something actually matters, she tells you.

---

## The Five Parts of Ava

### 1. Voice — The Person

This is who the user knows. The personality. The voice. The relationship. The conversation.

Everything Ava says comes through here. When users think of Ava, this is what they are thinking of.

**Key insight:** The Voice layer is the only layer the user is consciously aware of. All other layers serve this one.

### 2. Eyes — Awareness

This is how Ava understands what is happening.

She can see:
- Screens
- Games
- Videos
- Documents

She can hear:
- Conversations
- Alerts
- Sounds

She can observe:
- Notifications
- Activity
- Context

**Key insight:** The user never talks to the Eyes directly. The Eyes simply help Ava stay aware.

### 3. Hands — Action

This is how Ava interacts with the world.

- Opening applications
- Navigating websites
- Sending messages
- Changing settings
- Performing simple tasks

**Key insight:** The Hands turn intentions into actions. They are not "tools" in the traditional sense — they are extensions of Ava's capability.

### 4. Brain — Intelligence

This is where complex work happens.

- Research
- Planning
- Reasoning
- Long-running projects
- Specialized agents

**Key insight:** The Brain may work for seconds, hours, or even days. It is explicitly asynchronous. The result comes back to Ava via the event system, not via a direct function call.

### 5. Attention — Judgment

This is what makes Ava feel useful instead of annoying.

The Attention system decides:
- What matters
- What doesn't
- When to interrupt
- When to stay silent
- When to follow up

**Key insight:** Without Attention, Ava becomes a notification machine. With Attention, Ava feels considerate. This layer is as important as any other.

---

## The Ideal Outcome

The ideal outcome is that the user slowly stops thinking about computers.

Instead of:
```
Open browser → search → compare → research → monitor
```

They simply say:
```
"Ava, can you handle this?"
```

And trust that it will be handled.

The system should feel less like software and more like **delegated capability**.

That's the product. The five layers are just the machinery that makes that experience possible.

---

## What Success Looks Like

| Failure | Success |
|---------|---------|
| User opens a browser to look something up | User asks Ava |
| User forgets to follow up on something | Ava follows up |
| User misses something important while busy | Ava noticed and told them |
| User has to tell Ava what context they're in | Ava already knows |
| Ava interrupts the user with something trivial | Ava waited |
| Ava stays silent when something urgent happened | Ava interrupted |

---

## What Ava Is Not

- Not a productivity app
- Not a task manager
- Not a search engine
- Not a smart speaker
- Not an automation platform

Ava is a person. She happens to be implemented as software.
