import json
import os
import re

def checkinput(input:str) -> None:
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", input):
        print("Invalid input")
        raise SystemExit(1)

codec = os.getenv("CODEC_VERSION", "")
radio = os.getenv("RADIO_VERSION", "")
lib_codec = "libraries/DynamicPacketCodec/library.json"
lib_radio = "libraries/Radiocrafts_RC17xxHP_RC232/library.json"
if codec:
    checkinput(codec)
if radio:
    checkinput(radio)
if codec:
    data = json.load(open(lib_codec))
    data['version'] = codec
    json.dump(data, open(lib_codec, 'w'),indent=2)

if radio:
    data = json.load(open(lib_radio))
    data['version'] = radio
    json.dump(data, open(lib_radio, 'w'),indent=2)