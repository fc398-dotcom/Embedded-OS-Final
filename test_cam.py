
import asyncio
from aiohttp import web
from aiortc import RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
from av import VideoFrame
from picamera2 import Picamera2

# Initialize Raspberry Pi camera
cam = Picamera2()

cam.configure(
    cam.create_video_configuration(
        main={
            "size": (640, 480),
            "format": "RGB888"
        }
    )
)

cam.start()

pcs = set()


# Camera video stream
class CameraStreamTrack(VideoStreamTrack):

    async def recv(self):
        pts, time_base = await self.next_timestamp()

        frame = await asyncio.to_thread(cam.capture_array)

        video_frame = VideoFrame.from_ndarray(
            frame,
            format="bgr24"
        )

        video_frame.pts = pts
        video_frame.time_base = time_base

        return video_frame


# Serve webpage
async def index(request):
    return web.Response(
        text=HTML,
        content_type="text/html"
    )


# Handle WebRTC connection
async def offer(request):

    params = await request.json()

    browser_offer = RTCSessionDescription(
        sdp=params["sdp"],
        type=params["type"]
    )

    pc = RTCPeerConnection()
    pcs.add(pc)

    @pc.on("connectionstatechange")
    async def on_connectionstatechange():
        print("WebRTC connection:", pc.connectionState)

        if pc.connectionState == "failed":
            await pc.close()

        if pc.connectionState == "closed":
            pcs.discard(pc)

    print("New browser connected!")

    await pc.setRemoteDescription(browser_offer)

    pc.addTrack(CameraStreamTrack())

    answer = await pc.createAnswer()

    await pc.setLocalDescription(answer)

    print("WebRTC answer created!")

    return web.json_response({
        "sdp": pc.localDescription.sdp,
        "type": pc.localDescription.type
    })


# Clean up when server shuts down
async def on_shutdown(app):
    await asyncio.gather(
        *[pc.close() for pc in pcs],
        return_exceptions=True
    )

    pcs.clear()
    cam.stop()


# HTML webpage
HTML = """
<!DOCTYPE html>
<html>

<head>
    <title>Raspberry Pi Camera</title>

    <style>
        body {
            background: #171717;
            color: white;
            font-family: Arial;
            text-align: center;
            padding: 30px;
        }

        video {
            width: 80%;
            max-width: 900px;
            border-radius: 12px;
            background: black;
        }
    </style>
</head>

<body>

    <h1>Raspberry Pi Live Camera</h1>

    <p id="status">Connecting...</p>

    <video id="video" autoplay playsinline controls></video>

    <script>

        async function startCamera() {

            const video = document.getElementById("video");
            const status = document.getElementById("status");

            const pc = new RTCPeerConnection();

            pc.oniceconnectionstatechange = () => {
                console.log("ICE:", pc.iceConnectionState);
            };

            pc.onconnectionstatechange = () => {
                console.log("Connection:", pc.connectionState);
                status.innerText = "Connection: " + pc.connectionState;
            };

            pc.onicegatheringstatechange = () => {
                console.log("ICE gathering:", pc.iceGatheringState);
            };

            pc.addTransceiver("video", {
                direction: "recvonly"
            });

            pc.ontrack = (event) => {
                video.srcObject = event.streams[0];
                status.innerText = "Camera connected!";
            };

            const offer = await pc.createOffer();

            await pc.setLocalDescription(offer);

            // Wait for ICE gathering to finish
            await new Promise((resolve) => {

                if (pc.iceGatheringState === "complete") {
                    resolve();
                    return;
                }

                pc.addEventListener(
                    "icegatheringstatechange",
                    () => {
                        if (pc.iceGatheringState === "complete") {
                            resolve();
                        }
                    }
                );

            });

            // Send offer to Raspberry Pi
            const response = await fetch("/offer", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify(pc.localDescription)
            });

            if (!response.ok) {
                throw new Error("Server error: " + response.status);
            }

            const answer = await response.json();

            await pc.setRemoteDescription(answer);

        }

        startCamera().catch(error => {

            document.getElementById("status").innerText =
                "Error: " + error.message;

            console.error(error);

        });

    </script>

</body>
</html>
"""


# Start web server
app = web.Application()

app.router.add_get("/", index)
app.router.add_post("/offer", offer)

app.on_shutdown.append(on_shutdown)

web.run_app(app, host="0.0.0.0", port=8080)

