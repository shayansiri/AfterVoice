![AfterVoice](cover.png)

Send a voice note on Telegram and AfterVoice sends the next two messages for you

I built it so you can walk a client through a project and head straight into your next call

AfterVoice can send the brief as a PDF and forward a sample from another chat

## Give it a spin

Run this from the project folder with Bash and Python 3

    bash project demo

The demo skips the wait and never connects to Telegram

     40 seconds   Alex   New message
    120 seconds   Alex   Marked as read
    145 seconds   Alex   New message
    150 seconds   Alex   Marked as read
    150 seconds   Alex   Sent the project brief
    150 seconds   Alex   Forwarded the sample

## Why check twice

That second reply from Alex is easy to miss

Alex wrote back five seconds before the brief went out and the first check had already run

So I added one more check right before the first send

If the chat still has unread messages after three tries the app skips both sends for that voice note

## Set it up on Telegram

I run this on Linux with Python and Telethon

Get your API ID and API hash from Telegram

Create a bot with BotFather and have the token handy

    bash project setup
    bash project run

Open the bot from the account you just connected

Pick **First message** and **Second message** then tap **Preview** to see what will go out

Use **Skip a chat** for anyone you want to leave out before you tap **Turn on**

The bot handles the settings and your own account sends the messages

Each voice note you send in a private chat starts a fresh timer even if nobody replies

Leave forwarded messages in the bot chat so the app can find them later

The private folder holds your Telegram sessions and settings so keep it off GitHub

## What happens if the app goes down

I save each step in SQLite so the app can pick up a pending job after a restart

The tricky part is figuring out whether Telegram got a message right before a crash

Retrying could send it twice

AfterVoice flags that send for review so you can check the chat first

## Run the tests

    bash project test

The tests use a fake clock and a temporary database so you can try late replies and restarts without a Telegram account
