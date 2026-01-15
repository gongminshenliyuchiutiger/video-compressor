import subprocess
import shutil

def check_ffmpeg():
    print(f"shutil.which('ffmpeg'): {shutil.which('ffmpeg')}")
    try:
        subprocess.run(["ffmpeg", "-version"], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print("ffmpeg execution: Success")
    except FileNotFoundError:
        print("ffmpeg execution: FileNotFoundError")
    except Exception as e:
        print(f"ffmpeg execution: Error {e}")

if __name__ == "__main__":
    check_ffmpeg()
