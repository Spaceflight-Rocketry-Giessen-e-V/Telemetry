#include "Arduino.h"
#include "DynamicPacketCodec.h"

int main()
{
    uint8_t comp1 = 42;
    float comp2 = 4.2;

    Packet myPacket(
        new const_Component(0xFF, 8, 255),          // Constant start byte
        new parity_Component(),                     // Parity bit
        new uint8_t_Component(&comp1, 6, 0, 50),    // uint8_t component with a size of 6 bits, a minimum value of 0 and a maximum value of 50
        new float_Component(&comp2, 15, 0, 10)      // float component with a size of 15 bits, a minimum value of 0 and a maximum value of 10
    );
    uint8_t* packetBuf = myPacket.getPacketBuf();   // Get the automatically allocated packet buffer

    myPacket.encode();

    // Transmission...

    if(myPacket.decode() != 0)
    {
        // Error
    }

    // Data processing...
}
