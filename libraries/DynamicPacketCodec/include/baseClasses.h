#pragma once
#include "Arduino.h"

class Packet;

class Component
{
public:
	Component(uint8_t size, const uint8_t priority = 0);
	virtual void encode() = 0;
	virtual uint8_t decode() = 0;
	uint8_t size;
	uint8_t bitPosition;
	uint8_t priority;
	Packet* packetObj;
protected:
	void bitWriter(uint32_t dataBits) const;
	uint32_t bitReader(bool reset = true) const;
	void bitReset() const;
};

class Packet
{
public:
	template <typename... T> constexpr Packet(T... components)
	{
		static_assert((sizeof...(components) != 0), "Empty packets are not allowed.");
		static_assert((sizeof...(components) <= 255), "Maximum number of components exceeded.");

		Component* arr_tmp[] = {components...};
		componentCount = sizeof...(components);
		componentArr = new Component* [componentCount];

		// Initialize each component
		for (uint8_t i = 0; i < componentCount; i++)
		{
			arr_tmp[i]->packetObj = this;
			arr_tmp[i]->bitPosition = bitSize;
			bitSize = bitSize + arr_tmp[i]->size;
		}

		// Sort component according to priority
		uint8_t elem_tmp = 0;
		for (uint8_t prio_tmp = 0; ; prio_tmp++)
		{
			for (uint8_t i = 0; i < componentCount; i++)
			{
				if (arr_tmp[i]->priority == prio_tmp)
				{
					componentArr[elem_tmp] = arr_tmp[i];
					elem_tmp++;
				}
			}
			if (prio_tmp == 255)
				break;
		}
	}
	uint8_t getBitSize() const;
	uint8_t getByteSize() const;
	void encode() const;
	uint8_t decode() const;
	void setPacketBuf(uint8_t* packetBuf);
	uint8_t* getPacketBuf();
protected:
	Component** componentArr;
	uint8_t componentCount;
	uint8_t bitSize = 0;
	uint8_t* packetBuf = nullptr;
};
