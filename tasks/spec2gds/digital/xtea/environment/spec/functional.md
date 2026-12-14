# Functional Contract

## Reset and legal use

- **R006:** `reset_n` is active low and asserts asynchronously. Assertion aborts any operation and initializes the key and input block words to zero, mode to decrypt (`0`), the fixed round count to 32, the result to zero, and `ready` to `1`.
- **R007:** Reset may be deasserted asynchronously, but state advances only on rising `clk` edges. The first legal write may be sampled on the first rising edge after `reset_n=1`. A combinational read is legal immediately after deassertion.
- **R008:** A reset asserted during an operation aborts that operation; after reset the observable state is the reset state described in R006 and no pre-reset result is retained.

## Operation protocol

- **R009:** An operation uses the currently stored four key words, two input-block words, and mode. For the first operation after reset, no field write is mandatory: the reset defaults from R006 may be used directly, and software writes only the fields it intends to change. For each later operation, software likewise writes only the fields it intends to change; every other field retains its previously stored value as specified by R017. Request the operation by writing `8'h08` with `write_data[1]=1`.
- **R010:** For an accepted operation-request write, status remains ready through the rising edge that samples the write, becomes not-ready on the following rising edge, and becomes ready again when the result is complete.
- **R011:** With the fixed 32-round operation, completion occurs on the 66th rising edge after the rising edge that samples the request write. Operation latency is measured between those two edges and is therefore 66 cycles.
- **R012:** The final result remains readable until reset or until a later operation begins changing the result state. Result reads while `ready=0` are not final-result observations and shall not be relied upon.

## XTEA transformation

- **R013:** All additions, subtractions, and left shifts below operate modulo `2^32`. Right shifts are logical. Let `delta = 32'h9e3779b9`, input block `{v0,v1}`, and key words `{k[0],k[1],k[2],k[3]}` in descending register order.
- **R014:** Encryption performs exactly 32 iterations in this order:

```text
sum = 0
repeat 32 times:
    v0  = v0 + ((((v1 << 4) XOR (v1 >> 5)) + v1) XOR (sum + k[sum & 3]))
    sum = sum + delta
    v1  = v1 + ((((v0 << 4) XOR (v0 >> 5)) + v0) XOR (sum + k[(sum >> 11) & 3]))
```

- **R015:** Decryption performs exactly 32 iterations in this order:

```text
sum = delta * 32
repeat 32 times:
    v1  = v1 - ((((v0 << 4) XOR (v0 >> 5)) + v0) XOR (sum + k[(sum >> 11) & 3]))
    sum = sum - delta
    v0  = v0 - ((((v1 << 4) XOR (v1 >> 5)) + v1) XOR (sum + k[sum & 3]))
```

- **R016:** The 64-bit output is `{v0,v1}`. For key `128'h000102030405060708090a0b0c0d0e0f`, encrypting `64'h4142434445464748` yields `64'h497df3d072612cb5`; decrypting that value restores the plaintext.

## Corner cases

- **R017:** Mode, key, and block writes accepted while idle replace only the addressed field. Starting an operation reuses any fields not rewritten since reset or the preceding operation.
- **R018:** A control write with bit 1 clear does not start an operation. Bits other than the documented control and mode bits have no effect.
- **R019:** Holding `cs=1` and `we=1` across multiple rising edges repeats the addressed write on every edge for which `ready=1`.
