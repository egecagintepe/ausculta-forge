
# G3 endurance firmware candidate

This standalone ESP-IDF 5.5.1 project builds for the ESP32-S3. Its HELLO reports firmware 1.2.0 over canonical Profile B. G2 and its release package remain available for rollback.

- INMP441 accepts 48 kHz mono in blocks of 256 signed 24-bit samples from 32-bit I²S slots. The configured profile is GPIO4 BCLK, GPIO5 WS, GPIO6 SD, left slot. Verify the actual board and microphone wiring before hardware qualification.
- Session requests support block-aligned live targets up to 345,600,000 samples. The producer stops collecting logical samples at the requested target. The owner drains queued data and serves explicit STOP. Counters and timestamps use 64-bit arithmetic where needed. Timestamps are synthesized from a device timer anchor and nominal sample indexing. The physical clock rate needs measurement.
- The bounded microphone queue holds 24 blocks. Twelve I²S DMA descriptors and sixteen protocol queue slots bound buffering. When a queue fills, dropped samples and overflow telemetry make the loss visible. DMA overflow compromises continuity even if every packet reaches the host.
- The 1 ms session task feeds the watchdog. A one-second UART health line reports queue high-water, timestamp clamps and minimum internal heap. CDC carries binary frames. The host allows a stall only while the link can make forward progress within the firmware deadline.

## Offline validation

From the repository root in an activated ESP-IDF environment:

```powershell
idf.py -C firmware/candidates/g3_endurance -B "$PWD/firmware/build/g3-endurance" build
python firmware/candidates/g3_endurance/tests/validate_model.py --output firmware/build/g3-model-validation.json
```

The first command compiles the board image. The second explicitly models the microphone, USB byte budget, backpressure and virtual clock on a host. See the [Week 11 closeout](../../../docs/lab/2026-12-08/W11_PRELAB_CLOSEOUT.md) for the recorded evidence and approval gates.
