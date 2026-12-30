from pathlib import Path

import arrow
import click
import LXMF
import questionary as qu
import RNS
from custom_shell import Shell

APP_NAME = "lma"
APP_PATH = Path(click.get_app_dir(APP_NAME))
STORAGE_PATH = APP_PATH/"lxmf"
ID_PATH = APP_PATH/"identity"

RNS.Reticulum()
router = LXMF.LXMRouter(
    storagepath=str(STORAGE_PATH)
)

if ID_PATH.exists():
    identity = RNS.Identity.from_file(str(ID_PATH))
else:
    identity = RNS.Identity()
    identity.to_file(str(ID_PATH))

dest = router.register_delivery_identity(identity, display_name=qu.text("name").unsafe_ask())
messages: list[LXMF.LXMessage] = []
outbox: list[LXMF.LXMessage] = []

def prompt_print(text):
    print(f"\n{text}\n{shell.prompt}", flush=True, end="")

def on_delivered(m):
   prompt_print(f"Delivered \"{m.title_as_string()}\"")
   outbox.remove(m)
on_failed = lambda m: prompt_print(f"Failed to deliver \"{m.title_as_string()}\"")

def get_name(h):
    app_data = RNS.Identity.recall_app_data(h)
    if app_data:
        return LXMF.display_name_from_app_data(app_data)

def on_lxmf_message(message: LXMF.LXMessage):
    messages.append(message)
    print("\a", flush=True, end="")

router.register_delivery_callback(on_lxmf_message)

@click.command()
def write_send_msg():
    """Sends a message"""
    to = qu.select(
        "to",
        [qu.Choice(value=idnt.hex(), title=get_name(idnt)) for idnt in RNS.Identity.known_destinations]
    ).unsafe_ask()
    title = qu.text("title").unsafe_ask()
    text = qu.text("message").unsafe_ask()

    dest_hash = bytes.fromhex(to)

    to_dest = RNS.Destination(
        RNS.Identity.recall(dest_hash),
        RNS.Destination.OUT,
        RNS.Destination.SINGLE,
        LXMF.APP_NAME,
        "delivery",
    )

    msg = LXMF.LXMessage(
        to_dest,
        dest,
        text,
        title=title,
        desired_method=LXMF.LXMessage.DIRECT,
    )
    outbox.append(msg)
    msg.register_delivery_callback(on_delivered)
    msg.register_failed_callback(on_failed)
    send()

@click.command()
def list_ids():
    """Lists all announced identities and their usernames"""
    for user, data in RNS.Identity.known_destinations.items():
        name = LXMF.display_name_from_app_data(RNS.Identity.recall_app_data(user))
        last_seen = arrow.get(data[0]).humanize()
        has_path = RNS.Transport.has_path(user)
        print(
            f"{user.hex()}: {click.style(name, bold=has_path)} (last seen {last_seen})"
        )

@click.command()
def announce():
    """Announces your identity"""
    dest.announce()  # pyright: ignore[reportOptionalMemberAccess]

@click.command()
def read():
    global messages
    for message in messages:
        verified = " " if message.signature_validated else "!"
        sender = get_name(message.source_hash)
        timestamp = f"@ {arrow.get(message.timestamp).format("YYYY-MM-DD HH:mm:ss")}" if message.timestamp else ""
        print(f"{timestamp} [{verified}] {sender}:\n{message.title_as_string()}\n\t{message.content_as_string()}")
    messages = []

def send():
    """Sends all messages in outbox."""
    for msg in outbox:
        if not RNS.Transport.has_path(msg.destination.hash):  # pyright: ignore[reportOptionalMemberAccess]
            print("No route to destination.")
            RNS.Transport.request_path(msg.destination.hash)  # pyright: ignore[reportOptionalMemberAccess]
            continue
        router.handle_outbound(msg)

shell = Shell(prompt=f"{APP_NAME}> ", intro=f"Welcome to {APP_NAME}")
shell["send"] = write_send_msg
shell["ann"] = announce
shell["list"] = list_ids
shell["read"] = read
shell["resend"] = click.command(send)

def main():
    shell.run()
if __name__ == "__main__":
    main()
