#include "frameComponents.h"
#include "baseClasses.h"

// const FRAME COMPONENT

const_Component::const_Component(uint32_t value, uint8_t size, const uint8_t priority) : Component(size, priority)
{
	this->value = (0xFFFFFFFF >> (32 - size)) & value;
}

void const_Component::encode()
{
	bitWriter(value);
}

uint8_t const_Component::decode()
{
	uint32_t dataBits = bitReader();

	if (dataBits == value)
	{
		return 0;
	}
	else
	{
		return 1;
	}
}

// empty FRAME COMPONENT

empty_Component::empty_Component(uint8_t size) : Component(size, 0) {}

void empty_Component::encode() {}

uint8_t empty_Component::decode()
{
	return 0;
}

// parity FRAME COMPONENT

parity_Component::parity_Component(const uint8_t priority) : Component(1, priority) {}

void parity_Component::encode()
{
	uint8_t* packetBuf = packetObj->getPacketBuf();
	uint8_t parityBit = 0;
	for (uint8_t bytePos = 0; bytePos < this->packetObj->getByteSize(); bytePos++)
	{
		uint8_t count = 0;
		for (uint8_t bitPos = 0; bitPos < 8; bitPos++)
		{
			if (packetBuf[bytePos] & (1 << bitPos))
			{
				count++;
			}
		}
		parityBit ^= (count % 2 != 0);
	}

	bitWriter(parityBit);
}

uint8_t parity_Component::decode()
{
	uint8_t* packetBuf = packetObj->getPacketBuf();
	uint8_t count = 0;
	for (uint8_t bytePos = 0; bytePos < this->packetObj->getByteSize(); bytePos++)
	{
		for (uint8_t bitPos = 0; bitPos < 8; bitPos++)
		{
			if (packetBuf[bytePos] & (1 << bitPos))
			{
				count++;
			}
		}
	}
	bitReset();

	return (count % 2);
}

// cobs FRAME COMPONENT

cobs_Component::cobs_Component(uint8_t markerByte, uint8_t size, const uint8_t priority) : Component(size, priority)
{
	this->markerByte = markerByte;
}

void cobs_Component::encode()
{
	uint8_t* packetBuf = packetObj->getPacketBuf();
	uint8_t cobsByte = 0;
	for (uint8_t bytePos = 1; bytePos < this->packetObj->getByteSize(); bytePos++)
	{
		if (packetBuf[bytePos] == markerByte)
		{
			packetBuf[bytePos] = 0;
			if (cobsByte == 0)
			{
				bitWriter(bytePos);
			}
			else
			{
				packetBuf[cobsByte] = bytePos;
			}
			cobsByte = bytePos;
		}
	}
}

uint8_t cobs_Component::decode()
{
	uint8_t* packetBuf = packetObj->getPacketBuf();
	uint32_t tmp1 = 0;
	uint32_t tmp2 = bitReader();
	while ((tmp2 != 0x00) && (tmp2 < this->packetObj->getByteSize()))
	{
		tmp1 = tmp2;
		tmp2 = packetBuf[tmp1];
		packetBuf[tmp1] = markerByte;
	}
	return 0;
}