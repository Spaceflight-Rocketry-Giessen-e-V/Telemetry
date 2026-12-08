#include "baseClasses.h"

// Packet Class

uint8_t Packet::getBitSize() const
{
	return bitSize;
}

uint8_t Packet::getByteSize() const
{
	return (bitSize - 1) / 8 + 1;
}

void Packet::encode() const
{
	for (uint8_t i = 0; i < componentCount; i++)
	{
		componentArr[i]->encode();
	}
}

uint8_t Packet::decode() const
{
	for (uint8_t i = componentCount; i > 0; i--)
	{
		if (componentArr[i - 1]->decode() != 0)
		{
			return 1; // Error (parity, cobs, ...)
		}
	}
	return 0;
}

void Packet::setPacketBuf(uint8_t* packetBuf)
{
	this->packetBuf = packetBuf;
}

uint8_t* Packet::getPacketBuf()
{
	if (packetBuf != nullptr)
	{
		return packetBuf;
	}
	else
	{
		packetBuf = new uint8_t[getByteSize()];
		packetBuf[0] = 1;
		return packetBuf;
	}
}

// Component Class

Component::Component(uint8_t size, const uint8_t priority)
{
	// Permanent initialisations
	this->size = size;
	this->priority = priority;

	// Temporary initialisations
	this->bitPosition = 0;
	this->packetObj = nullptr;
}

void Component::bitWriter(uint32_t dataBits) const
{
	dataBits = dataBits & (0xFFFFFFFF >> (32 - size));
	uint8_t* packetBuf = packetObj->getPacketBuf();
	uint8_t tempRemainingSize = size;
	uint8_t tempBitPosition = bitPosition % 8;
	uint8_t tempBytePosition = bitPosition / 8;
	while (true)
	{
		uint8_t bitsInByte = 8 - tempBitPosition;
		if (bitsInByte >= tempRemainingSize)
		{
			packetBuf[tempBytePosition] &= ((0xFF << bitsInByte) | (0xFF >> (tempRemainingSize + 8 - bitsInByte)));
			packetBuf[tempBytePosition] |= (dataBits & ((uint32_t)0x000000FF >> (8 - tempRemainingSize))) << (bitsInByte - tempRemainingSize);
			break;
		}
		else
		{
			packetBuf[tempBytePosition] &= (0xFF << bitsInByte);
			packetBuf[tempBytePosition] |= (dataBits & (((uint32_t)0x000000FF >> tempBitPosition) << (tempRemainingSize - bitsInByte))) >> (tempRemainingSize - bitsInByte);
			tempRemainingSize = tempRemainingSize - bitsInByte;
			tempBitPosition = 0;
			tempBytePosition = tempBytePosition + 1;
		}
	}
}

uint32_t Component::bitReader(bool reset) const
{
	uint32_t dataBits = 0;
	uint8_t* packetBuf = packetObj->getPacketBuf();
	uint8_t tempRemainingSize = size;
	uint8_t tempBitPosition = bitPosition % 8;
	uint8_t tempBytePosition = bitPosition / 8;
	while (true)
	{
		uint8_t bitsInByte = 8 - tempBitPosition;
		if (bitsInByte >= tempRemainingSize)
		{
			dataBits |= (((uint32_t)packetBuf[tempBytePosition] & (((uint32_t)0x000000FF >> (8 - tempRemainingSize)) << (bitsInByte - tempRemainingSize))) >> (bitsInByte - tempRemainingSize));
			break;
		}
		else
		{
			dataBits |= ((uint32_t)packetBuf[tempBytePosition] & ((uint32_t)0x000000FF >> tempBitPosition)) << (tempRemainingSize - bitsInByte);
			tempRemainingSize = tempRemainingSize - bitsInByte;
			tempBitPosition = 0;
			tempBytePosition = tempBytePosition + 1;
		}
	}
	if (reset)
	{
		bitReset();
	}
	return dataBits;
}

void Component::bitReset() const
{
	bitWriter(0x00000000);
}