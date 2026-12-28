from pathlib import Path

import arrow
import click
import LXMF
import questionary as qu
import RNS
from custom_shell import Shell

APP_NAME = "lma"
WHO = qu.text("name").unsafe_ask()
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

dest = router.register_delivery_identity(identity, display_name=WHO)
messages: list[LXMF.LXMessage] = []

def prompt_print(text):
    print(f"\n{text}\n{shell.prompt}", flush=True, end="")

on_delivered = lambda m: prompt_print(f"Delivered \"{m.title_as_string()}\"")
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
def send_msg():
    """Sends a message"""
    title = qu.text("title").unsafe_ask()
    text = qu.text("message").unsafe_ask()
    to = qu.select(
        "to",
        [qu.Choice(value=idnt.hex(), title=get_name(idnt)) for idnt in RNS.Identity.known_destinations]
    ).unsafe_ask()

    dest_hash = bytes.fromhex(to)

    to_dest = RNS.Destination(
        RNS.Identity.recall(dest_hash),
        RNS.Destination.OUT,
        RNS.Destination.SINGLE,
        LXMF.APP_NAME,
        "delivery",
    )
    if not RNS.Transport.has_path(to_dest.hash):
        print("No route to destination. Please try again.")
        RNS.Transport.request_path(to_dest.hash)
        return

    msg = LXMF.LXMessage(
        to_dest,
        dest,
        text,
        title=title,
        desired_method=LXMF.LXMessage.DIRECT,
    )
    msg.register_delivery_callback(on_delivered)
    msg.register_failed_callback(on_failed)
    router.handle_outbound(msg)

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
        verified = "" if message.signature_validated else "!"
        sender = get_name(message.source_hash)
        timestamp = f"@ {arrow.get(message.timestamp).format("YYYY-MM-DD HH:mm:ss")}" if message.timestamp else ""
        print(f"{timestamp} [{verified}] {sender}:\n{message.title_as_string()}\n\t{message.content_as_string()}")
    messages = []

shell = Shell(prompt=f"{APP_NAME}> ", intro=f"Welcome to {APP_NAME}")
shell["send"] = send_msg
shell["ann"] = announce
shell["list"] = list_ids
shell["read"] = read

@click.command()
@click.option("-v", "--verbose", type=bool, default=False, flag_value=True)
def main(verbose):
    RNS.loglevel = 5 if verbose else 0
    shell.run()
if __name__ == "__main__":
    main()
