import os
import sys
import subprocess
import re
from compressor import get_ffmpeg_path

def create_test_video(path):
    ffmpeg = get_ffmpeg_path()
    print(f"Creating test video at: {path}")
    print(f"Using ffmpeg: {ffmpeg}")
    
    # generate 1 second video
    subprocess.run([
        ffmpeg, "-y", 
        "-f", "lavfi", "-i", "testsrc=duration=1:size=640x360:rate=30",
        "-c:v", "libx264", 
        path
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def test_duration(path):
    ffmpeg_cmd = get_ffmpeg_path()
    print(f"Testing duration for: {path}")
    
    try:
        result = subprocess.run(
            [ffmpeg_cmd, "-i", path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding='utf-8',
            errors='replace',
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        )
        
        output = result.stderr
        print("--- ffmpeg stderr output ---")
        print(output)
        print("----------------------------")
        
        match = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", output)
        if match:
            hours, minutes, seconds = match.groups()
            total_seconds = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
            print(f"Found duration: {total_seconds}")
            return total_seconds
        else:
            print("Failed to match regex!")
            
    except Exception as e:
        print(f"Exception: {e}")
    
    return 0

if __name__ == "__main__":
    # Test with a filename containing spaces and Chinese characters
    test_file = "test_video_ 中文 測試.mp4"
    if os.path.exists(test_file):
        os.remove(test_file)
        
    try:
        create_test_video(test_file)
        test_duration(test_file)
    except Exception as e:
        print(f"Setup failed: {e}")
    finally:
        if os.path.exists(test_file):
            # cleanup
            try:
                os.remove(test_file)
            except:
                pass
