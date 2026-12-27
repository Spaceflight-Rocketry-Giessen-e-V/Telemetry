# Dynamic Packet Codec Library

A library for dynamically encoding and decoding telemetry data packets and handling the packet framing.

&rarr; [Find this library in the PlatformIO Registry!](https://registry.platformio.org/libraries/sprog-ev/DynamicPacketCodec) &larr;

- [Features](#features)
- [Limitations](#limitations)
- [Examples](#examples)
- [Documentation](#documentation)
    - [General Usage](#general-usage)
    - [Component Priorities](#component-priorities)
    - [Implemented Data Components](#implemented-data-components)
    - [Implemented Frame Components](#implemented-frame-components)
    - [Creating Custom Components](#creating-custom-components)
- [Contributing](#contributing)
- [License](#license)

---

## Features

- Encode data into a bit sequence
- Decode a bit sequence back to the original data
- Implementation of frame components like parity and COBS
- Easily customizable for different packet structures
- Simple addition of new data and frame components

**What's new in version 2?**

- Packet object stores the component in an array instead of a vector, thereby removing an external dependency
- Simplified packet object API, especially for setting the component structure and setting/getting the byte buffer
- Adjusted component object API, thereby simplified addition of new components
- Error handling for zero and too large component counts

## Limitations

- Memory intensive when using many components
- Not completely dynamic yet: the packet size has to be known in advance for certain frame components like COBS
- No detailed error handling is implemented so far
- Size limitations: the packet is currently limited to max. 255 bits (~32 bytes) in total as well as to max. 255 components with max. 32 bits per components.

## Examples

- [Simple Packet Encoding/Decoding](examples/packetEncodingDecoding.cpp)

## Documentation

### General Usage

#### Including the library

Check our own [installation guide](https://github.com/Spaceflight-Rocketry-Giessen-e-V/Telemetry/blob/main/docs/user_manual.md#libraries-usage) or the [PlatformIO Registry installation guide](https://registry.platformio.org/libraries/sprog-ev/DynamicPacketCodec/installation).

#### Initializing a packet object

During the packet object initialisation, the components are added.

Packet with one `uint8_t` component:

```c
uint8_t myVariable = 5;
Packet myPacket(new uint8_t_component(&myVariable, 3, 0, 63));
```

Packet with multiple components:
```c
Packet myPacket(
	new uint8_t_component(&myVar1, 3, 0, 63),
	new uint8_t_component(&myVar2, 4, 127, 255),
	new float_component(&myVar3, 6, 0, 5)
);
```

#### Allocating the byte buffer

There are two options for allocating a byte buffer:

**1) Automatic allocation**
```c
uint8_t* packetBuffer = myPacket.getPacketBuf();
```

**2) Manual allocation**
Manual allocation can be used for example, when two packet objects share the same byte buffer.
```c
uint8_t* packetBuffer = new uint8_t[myPacket.getByteSize()];
myPacket.setPacketBuf(packetBuffer);
```

#### Encoding the packet

The components will be encoded in the order of their priorities.

```c
myPacket.encode();
```

#### Transmitting & receiving the Packet

```c
// Transmitting
for (uint8_t i = 0; i < myPacket.getByteSize(); i++)
{
	Serial.write(packetBufferTX[i]);
}

// Receiving
for (uint8_t i = 0; i < myPacket.getByteSize(); i++)
{
	packetBufferRX[i] = Serial.read();
}
```

#### Decoding the received bytes

The components will be decoded in the opposite order of their priorities. The according variables will be updated automatically.

```c
myPacket.decode();
```

### Component Priorities

#### Overview

The order, in which components appear in the encoded byte buffer, is determined only by the order during the initialisation of the packet object. In the following example, the encoded value of `myVar1` appears before the encoded value of `myVar2`.
```c
Packet myPacket(
	new uint8_t_component(&myVar1, 4, 0, 255),
	new uint8_t_component(&myVar2, 4, 0, 255)
);
```

The chronolocial order, in which the components are encoded, is determined by the component priorities with components with lower priorities being encoded first. In the following example, `myVar2` in encoded before `myVar1`.
```c
uint8_t prio1 = 1;
uint8_t prio2 = 0;
Packet myPacket(
	new uint8_t_component(&myVar1, 4, 0, 255, prio1),
	new uint8_t_component(&myVar2, 4, 0, 255, prio2)
);
```

When two components have the same priority, the chronolocial order depends on the order during the packet initialisation (see above). The chronolical order is especially important for framing components: a parity bit has to be set after all data bits are already encoded.

#### Default priorities

All components possess default priorities. They can be altered if necessary. Components with other priorities can be easily implemented.

- `0`-`126`: Range for custom priorities
- `0`: All data components, constant and empty frame components
- `1`: Parity bit
- `127`: Consistent Overhead Byte Stuffing (COBS), should be the last alteration before transmittion
- `255`: Custom priority for components which should not be altered by frame components. Examples:
    - Unique End Byte
    - Components which get appended during receiving (for example RSSI indication)

### Implemented Data Components

Data components represent some sort of data variable and don't interact with other components inside the packet. The respective variable is linked by a pointer so that the `encode()` and `decode()` functions can access and alter the values. Data components have a default priority of `0`, which means that they can be altered by frame components. The `decode()` function always returns `0` (success).

#### `uint8_t`

```c
uint8_t_Component(uint8_t* value, uint8_t size, const uint8_t min, const uint8_t max, const uint8_t priority = 0)
```

The `value` will be stretched to the `min`-`max`-interval.

For example, a component with `size = 2`, `min = 10`, `max = 40` has a resolution of `10`. Values below `10` and between and including `10` and `19` will be encoded as `0b00`, values between and including `20` and `29` as `0b01` etc. 

#### `float`

```c
float_Component(float* value, uint8_t size, const float min, const float max, const uint8_t priority = 0)
```

The `value` will be stretched to the `min`-`max`-interval.

#### `char`

```c
char_Component(uint8_t* value, const uint8_t priority = 0)
```

Upper case letters will be altered to lower case letters. Letters will be encoded in the interval `1` to `'z'-'a'+1`. All other chars will be encoded as `0`.

### Implemented Frame Components

Frame components serve special purposes in the packet and might alter the data components or lower priority frame components.

#### `const`

```c
const_Component(uint32_t value, uint8_t size, const uint8_t priority = 0)
```

Constant bit sequence with up to 32 bits. The `decode()` function returns `0`, if the relevant bit sequence matches the `value`.

#### `empty`

```c
empty_Component(uint8_t size)
```

Empty bit sequence with up to 256 bits. The `encode()` function doesn't change the byte buffer and the `decode()` function always return `0` without resetting the bit sequence (`bitReset()` is not called).

#### `parity`

```c
parity_Component(const uint8_t priority = 1)
```

Parity bit to ensure even parity. The `decode()` function returns `0`, if the parity is even.

#### `cobs`

```c
cobs_Component(uint8_t markerByte, uint8_t size, const uint8_t priority = 127)
```

Ensures no unwanted occurances of the `markerByte` in the encoded byte sequence. The `size` has to be set according to the total packet size: `ceil(log2(byteSize))`. If a, for example constant, occurance of the `markerByte` should not be altered, a higher priority has to be chosen for it. The `decode()` function always returns `1` (no success), if the COBS chain is malformed (cyclic, backward, out-of-range etc.).

See the [Packet Structure Documentation](/docs/packet_structure.md) for a more detailed explanation of the COBS algorithm.

### Creating Custom Components

The following guide only covers the default component structure. Please see the definitions of the already implemented components as additional examples.

The declarations of custom components should be included in the `dataComponents.h` or `frameComponents.h` files. The definitions should be included in the `dataComponents.cpp` or `frameComponents.cpp` files.

#### (1) Declaration of the class:
```c
class myComponent : public Component
{
public:
	myComponent(const uint8_t priority = 0);
	void encode() override;
	uint8_t decode() override;
protected:
};
```
`myComponent` is the name of the new component. In the constructor, all necessary variables can be passed as parameters. Under `protected`, any custom variables can be declared. The `encode()` and `decode()` declarations should not be altered.

#### (2) Definition of the constructor:
```c
myComponent::myComponent(const uint8_t priority) : Component(size, priority)
{}
```
The `size` parameter of the `Component` constructor has to be set with a parameter of the `myComponent` constructor or as a const value. Inside the curly brackets, custom `protected` variables can be set.

#### (3) Definition of the `encode()` function:
```c
void myComponent::encode()
{
	uint32_t dataBits = ...;

	bitWriter(dataBits);
}
```
The `dataBits` variable has to be set according to the desired encoding scheme.

#### (4) Definition of the `decode()` function:
```c
uint8_t myComponent::decode()
{
	uint32_t dataBits = bitReader();

	return 0;
}
```
With the extracted `dataBits`, any operation can be done (for example the linked variable can be updated). In case of the decoding scheme failing (for example failed parity check), a nonzero value should be returned.

If the byte buffer should not be set to zero at the according position of the component, `bitReader(false)` should be used.

## Contributing

The same contribution guideline as for the parent project applies. Read more under [github.com/Spaceflight-Rocketry-Giessen-e-V/Telemetry](https://github.com/Spaceflight-Rocketry-Giessen-e-V/Telemetry/blob/main/CONTRIBUTING.md). 

Please use the `Firmware` label when creating an issue.

## License

The same license as for the parent project applies. Read more under [github.com/Spaceflight-Rocketry-Giessen-e-V/Telemetry](https://github.com/Spaceflight-Rocketry-Giessen-e-V/Telemetry/blob/main/LICENSE).