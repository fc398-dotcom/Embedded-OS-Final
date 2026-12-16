import asyncio
import cv2
from aiohttp import web
from aiortc import RTCPeerConnection, RTCSessionDescription
from aiortc import VideoStreamTrack
from av import VideoFrame
from picamera2 import Picamera2

cam = Picamera2()
cam.configure(
    cam.create_video_configuration(
        main={
            "size": (640,480),
            "format": "RGB888"
        }
    )
)

cam.start()
pcs = set()

class CameraStreamTrack(VideoStreamTrack):
    async def recv(self):
        pts, time_base = await self.next_timestamp()

        frame = await asyncio.to_thread(
            cam.capture_array
        )


        video_frame = VideoFrame.from_ndarray(
            frame,
            format="bgr24"
        )

        video_frame.pts = pts
        video_frame.time_base = time_base

        return video_frame
async def index(request):
    return web.Response(
        text=HTML,
        content_type="text/html"
    )

async def offer(request):
    params = await request.json()
    offer = RTCSessionDescription(
        sdp=params["sdp"],
        type=params["type"]
    )

    pc = RTCPeerConnection()
    pcs.add(pc)
    
    @pc.on("connectionstatechange")
    async def on_connectionstatechange():
        print("webRTC connection:", pc.connectionState)

    print('New Browser added!')

    await pc.setRemoteDescription(offer)
    
    pc.addTrack(CameraStreamTrack())

    aswer = await pc.createAnswer
    await pc.setLocalDescription(answer)
    
    print("Web created!")

    return web.json_response({
        "sdp": pc.localDescription.sdp,
        "type": pc.localDescription.type
    })

async def on_shutdown(app):
    await asyncio.gather(
        *[pc.close() for pc in pcs]
    )

    cam.stop()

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
            text-alighn: center;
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
                console.log("ICE":, pc.iceConnectionState);
            };

            pc.onconnectionstatechange = () => {
                console.log("Connection:", pc.connectionState);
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
            });

            pc.onconnectionstatechange = () => {
                status.innerText = "Connection: " + pc.connectionState;
            });

            const offer = await pc.createOffer();
            await pc.setLocalDescription(offer);

            //Wait for ICE gathering to complete
            await new Promise((resolve) => {
                if (pc.iceGatheringState === "complete") {
                    resolve();
                    return;
                }

                pc.addEventListener(
                    "icegatheringstatechange"'
                    () => {
                        if (pc.iceGatheringState === "complete") {
                            resolve();
                        }
                    }
                };
            });

            const response = await fetch("/offer", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify(pc.localDescription)
            });

            const answer = await response.json()
            await pc.setRemoteDescription(answer);
        }

        startCamera().catch(error => {
            document.getElementById("status").innerText =
                "Error: " + error;
            console.error(error);
        });

    </script>

</body>
</html>
"""
app = web.Application()
app.router.add_get("/", index)
app.router.add_post("/offer", offer)
app.on_shutdown.append(on_shutdown)
web.run_app(app, host="0.0.0.0", port=8080)
            


