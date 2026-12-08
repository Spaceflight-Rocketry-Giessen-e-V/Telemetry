import json
import os
import re

def checkinput(input:str) -> None:
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", input):
        print("Invalid input")
        return False
    else:
        return True

DynamicPacketCodec_JSON = "libraries/DynamicPacketCodec/library.json"
Radiocrafts_RC17xxHP_RC232_JSON = "libraries/Radiocrafts_RC17xxHP_RC232/library.json"
    
DynamicPacketCodec_Version = os.getenv("DYNAMICPACKETCODEC_VERSION", "")
Radiocrafts_RC17xxHP_RC232_Version = os.getenv("RADIOCRAFTS_RC17XXHP_RC232_VERSION", "")

if DynamicPacketCodec_Version:
    if checkinput(DynamicPacketCodec_Version):
        data = json.load(open(DynamicPacketCodec_JSON))
        data['version'] = DynamicPacketCodec_Version
        json.dump(data, open(DynamicPacketCodec_JSON, 'w'), indent = 2)

if Radiocrafts_RC17xxHP_RC232_Version:
    if checkinput(Radiocrafts_RC17xxHP_RC232_Version):
        data = json.load(open(Radiocrafts_RC17xxHP_RC232_JSON))
        data['version'] = Radiocrafts_RC17xxHP_RC232_Version
        json.dump(data, open(Radiocrafts_RC17xxHP_RC232_JSON, 'w'), indent = 2)