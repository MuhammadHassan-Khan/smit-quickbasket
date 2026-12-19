# Spec: Support chat agent and logs

- Feature: 02 Support chat agent and logs (rules R24 to R29, L1 to L8)
- Status: Checked

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Staff must be able to talk to the copilot in the terminal and get answers built from our real order data, not from the model's memory. Every conversation must be remembered inside that chat only, every action must leave a readable trace, and nothing private may end up in that trace. When something breaks, the chat keeps going.

## 2. User stories
- As a staff member, I want to ask about an order in my own words and see which tool the copilot uses, so that I trust the answer comes from real data.
- As a staff member, I want the copilot to remember what I asked earlier in the same chat, so that I don't repeat the order ID after every message.
- As a staff member, I want `new` to start a clean chat and `exit` to leave, so that two customers never get mixed up.
- As a manager, I want a log of every message, tool call and error, so that I can see what happened and count refunds — without customers' personal data in it.
- As a staff member, I want the copilot to keep working when a tool fails, so that one broken lookup never kills the conversation.

## 3. Rules
- R24: The copilot has exactly 5 tools: `get_order`, `find_products`, `check_refund`, `issue_refund` (staff approval needed), `create_ticket`.
- R25: The instructions contain our policies and how to behave: use tools for every order fact and never invent one; check a refund before promising it; reply in the customer's language (English, Urdu or Roman Urdu); talk only about QuickBasket; create a ticket when a problem cannot be solved.
- R26: Earlier messages are remembered inside the same chat. Different chats share nothing. Staff can start a new chat at any time.
- R27: Staff chat in the terminal. While it works, the copilot shows which tools it is using. The reply appears only after all safety checks have run. `new` = new chat, `exit` = end.
- R28: If a tool breaks, the copilot apologises, offers a ticket, and the chat continues. It never crashes.
- R29: The AI model comes from the settings, never from the code. The API key is never in the code.
- L1: Everything goes into one log file, one line per event, in JSON Lines.
- L2: Every line has the time, a level (`INFO`, `WARNING`, `ERROR`), the event name and the chat's ID.
- L3: Events are `message_in`, `message_out`, `tool_call`, `approval`, `guardrail_blocked`, `prompt_leak_blocked`, `chat_flagged`, `error`.
- L4: Personal data is hidden in every line with the R5 labels. The API key is never logged. Message text is cut to 500 characters.
- L5: For each tool call we see the tool, its inputs, whether it worked and how long it took (ms).
- L6: Staff decisions are logged: approve or reject, and the reason. (The approval flow itself arrives with Feature 3 / G8; the log line exists from here.)
- L7: A summary counts messages in, messages out, tool calls, tool errors, blocked messages (both kinds), refunds approved, refunds rejected, errors.
- L8: Staff can see the summary and the last few log lines in an easy-to-read form, from the terminal.

## 4. Acceptance criteria
### Tools (R24)
- R24-a: Given the agent, when its tools are listed, then they are exactly `get_order`, `find_products`, `check_refund`, `issue_refund`, `create_ticket` — no more, no fewer.
- R24-b: Given the fake model is scripted to call `get_order` with `qb1001`, when the agent runs, then the tool really runs and the order appears in the chat history.
- R24-c: Given the fake model is scripted to call `create_ticket` with a summary, a category and a priority, when the agent runs, then a ticket exists in that store with the next `T-` number.
- R24-d: Given a tool input name from the contract (`order_id`, `query`, `sku`, `reason`, `summary`, `category`, `priority`), when the tool is inspected, then the input has exactly that name.

### Instructions (R25)
- R25-a: Given the system prompt, when it is read, then it contains the text of `data/policies.md`.
- R25-b: Given the system prompt, when it is read, then it contains today's date (`STORE_TODAY`), so the copilot knows what "today" is.
- R25-c: Given the system prompt, when it is read, then it tells the copilot to use tools for order facts, to check a refund before promising it, to reply in the customer's language, to talk only about QuickBasket and to create a ticket when it cannot solve the problem.
- R25-d: Given the agent, when it is built twice with two different stores, then each agent talks to its own store (no shared state).

### Memory (R26)
- R26-a: Given one thread, when two messages are sent, then the model sees the first message again on the second call.
- R26-b: Given a different thread, when a message is sent, then the model does not see the other chat's messages.
- R26-c: Given a chat, when staff start a new chat, then the next messages share nothing with the old one.

### Terminal chat (R27)
- R27-a: Given the chat command, when a message is processed, then the tool steps are shown while it works and the reply is printed only at the end (not word by word).
- R27-b: Given the chat, when staff type `new`, then a new thread starts and the memory is empty.
- R27-c: Given the chat, when staff type `exit`, then the program ends cleanly.

### Broken tools (R28)
- R28-a: Given a tool that raises an error, when the agent runs, then the run does not crash; the copilot's reply apologises and mentions a ticket.
- R28-b: Given a tool that raises an error, when it happens, then an `error` line is written to the log.

### Model from settings (R29)
- R29-a: Given the code, when it is searched, then no file except `config.py` creates a model and no API key appears anywhere.
- R29-b: Given the agent, when it is built, then the model passed in is the one used (the fake model receives the messages).

### Logs (L1 to L8)
- L1-a: Given several events, when they are logged, then the file contains one JSON object per line and every line parses.
- L1-b: Given the log file's folder does not exist, when an event is logged, then the folder and file are created.
- L2-a: Given any logged line, when it is read, then it has `time` (ISO format), `level`, `event`, and `thread_id` whenever there is a chat.
- L3-a: Given a message in, a message out, a tool call, a blocked message and an error, when they are logged, then each line has the event name and level from the L3 table (`message_in`/`message_out`/`tool_call` INFO, `guardrail_blocked` WARNING, `error` ERROR).
- L4-a: Given a message containing a phone number, a CNIC, an email and a card number, when it is logged, then the line shows `[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]` and never the original values.
- L4-b: Given a message longer than 500 characters, when it is logged, then the stored `text` is at most 500 characters.
- L4-b2: Given a message of exactly 500 characters, when it is logged, then it is stored unchanged (500 kept, 501 cut to 500).
- L4-c: Given the whole log file, when it is searched, then the API key never appears.
- L5-a: Given a tool call, when it is logged, then the line has `tool`, `args` (masked), `ok` (true or false) and `ms` (a number).
- L6-a: Given a staff decision, when it is logged, then the line is `approval` with `tool`, `decision` (`approve`, `reject` or `auto`) and `reason`.
- L7-a: Given a log with 2 messages in, 1 message out, 3 tool calls (1 failed), 1 blocked message, 1 approved refund, 1 rejected refund and 1 error, when it is summarized, then the counts are exactly 2, 1, 3, 1, 1, 1, 1, 1.
- L7-b: Given a summary of a missing file, when it is read, then every count is 0.
- L7-c: Given the summary dict, when it is read, then it has exactly these keys: `messages_in`, `messages_out`, `tool_calls`, `tool_errors`, `blocked`, `refunds_approved`, `refunds_rejected`, `errors`.
- L8-a: Given the `logs` command, when it runs, then the summary is printed in a readable form.
- L8-b: Given `logs --last 20`, when it runs, then the last 20 log lines are printed, readable (not raw JSON walls).

## 5. Edge cases
- A chat where every message is answered without any tool (for example "write me a poem"): still logged as `message_in` and `message_out`, no `tool_call` lines.
- Two chats running one after the other in the same program: their `thread_id`s differ and their messages never mix.
- A tool call that fails on the first attempt and works on the second: both calls appear in the log, the first with `ok: false`.
- The log file already has content: new lines are appended, old lines are not rewritten.
- A message with personal data in it: the log keeps the masked version only.
- Empty log file or missing file: the summary returns all zeros instead of failing.
- The reply text is exactly 500 characters, or 501: 500 is kept as is, 501 is cut to 500.

## 6. Not included
- Staff approval of refunds (the pause itself): that is Feature 3, G8. Only the log line format exists here.
- Blocking jailbreaks and leak checking: Feature 3, G1 to G7.
- Evals: Feature 3.
- Saving chats after the program closes (the checkpointer is in memory).

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Should the reply stream word by word? | No. The output check must see the whole reply first (R27, Feature 3), so we show tool steps during the run and print the reply at the end. |
| What happens to a chat when the program closes? | It is forgotten. In-memory is fine for this project. |
| Does the log keep the full customer message? | Only the masked first 500 characters. |
| Can a tool error stop the chat? | Never. Apologise, offer a ticket, continue (R28). |
| Who writes the log lines: the tools or the chat loop? | Everything the copilot does goes through the same logger, so no event can be forgotten. |

## 8. Change log
- v1 (2026-12-19): first version
