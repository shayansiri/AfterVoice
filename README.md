![AfterVoice](cover.png)

## Send a voice note and get back to work

Imagine sending the same two messages after every voice note

A project brief and a sample from another chat

I built AfterVoice to handle that part

Pick both messages in Telegram and set the timing once

## The last five seconds

The tricky bit was a reply that came in after the first read check

Here is the test case I used to catch it

At 120 seconds the app marks the chat as read

At 145 seconds a new reply lands

At 150 seconds the app checks the chat again before sending the pair

If the app cannot confirm the read it holds back both messages for that voice note

## Try it offline

From the project folder run this with Bash and Python 3

    bash project demo

You can watch all 150 seconds play out in a moment without signing in or sending a real message

## Hook it up to Telegram

I built this on Linux with Python and Telethon and used SQLite to keep track of each chat

Run setup first and enter your Telegram API details and bot token in the terminal

    bash project setup
    bash project run

Open the bot from the same account and preview both messages before you turn it on

Each voice note you send in a private chat gets its own pair even if nobody replies

You can skip specific chats and mix text with photos or files or forwarded messages

Keep forwarded messages in the bot chat so the app can find them later

Keep the private folder off GitHub since it holds your login sessions and settings

## What happens after a restart

SQLite remembers which step each chat reached

If the app stops halfway through a send and delivery is unclear it flags that job for review instead of sending the same message twice

## Run the tests

    bash project test

The tests use a virtual clock and a temporary database so you can check late replies and restarts without a Telegram account
