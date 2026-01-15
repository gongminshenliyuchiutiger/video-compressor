import os
import sys
import subprocess
import re

def get_ffmpeg_path():
    """
    Get the path to ffmpeg executable.
    Handles dev environment (local bin folder) and PyInstaller bundle (sys._MEIPASS).
    """
    ffmpeg_filename = "ffmpeg.exe" if os.name == 'nt' else "ffmpeg"
    
    # Check if running in PyInstaller bundle
    if hasattr(sys, '_MEIPASS'):
        # In the bundle, we'll put it in 'bin' folder inside the temp dir or root depending on spec
        # Let's try root first, then bin
        path_in_root = os.path.join(sys._MEIPASS, ffmpeg_filename)
        path_in_bin = os.path.join(sys._MEIPASS, 'bin', ffmpeg_filename)
        
        if os.path.exists(path_in_root):
            return path_in_root
        if os.path.exists(path_in_bin):
            return path_in_bin
            
    # Check local development 'bin' folder
    local_bin = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bin', ffmpeg_filename)
    if os.path.exists(local_bin):
        return local_bin
        
    # Fallback to system path
    return "ffmpeg"

def get_video_duration(input_path):
    """
    Get video duration in seconds using ffmpeg.
    """
    ffmpeg_cmd = get_ffmpeg_path()
    try:
        # Run ffmpeg -i to get info
        result = subprocess.run(
            [ffmpeg_cmd, "-i", input_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding='utf-8',
            errors='replace',
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        )
        # Look for "Duration: 00:00:00.00"
        output = result.stderr
        match = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", output)
        if match:
            hours, minutes, seconds = match.groups()
            total_seconds = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
            return total_seconds
    except Exception as e:
        print(f"Error getting duration: {e}")
    return 0

def compress_video(input_path, output_path, crf=23, target_size_mb=0, downscale=False):
    """
    Compresses a video file using ffmpeg.
    
    Args:
        input_path (str): Path to source video.
        output_path (str): Path to save compressed video (mp4).
        crf (int): Constant Rate Factor (18-28 is good range). Lower is better quality.
        target_size_mb (float): If > 0, attempts to reach this size using bitrate control.
        downscale (bool): If True, scales video to 720p height (maintenance aspect ratio).
        
    Returns:
        bool: True if successful
        str: Message
        int: Original size
        int: New size
    """
    orig_size = 0
    new_size = 0
    
    ffmpeg_cmd = get_ffmpeg_path()
    
    try:
        if not os.path.exists(input_path):
            return False, "檔案不存在 (File not found)", 0, 0
            
        orig_size = os.path.getsize(input_path)
        
        # Prepare valid output path (force .mp4 extension)
        base, _ = os.path.splitext(output_path)
        if not output_path.lower().endswith(".mp4"):
            output_path = base + ".mp4"
            
        # Basic ffmpeg command construction
        cmd = [ffmpeg_cmd, "-y", "-i", input_path]
        
        # Video filters
        filters = []
        if downscale:
            # Scale to 720p height, keep aspect ratio, ensure divisibility by 2
            filters.append("scale=-2:720")
            
        if filters:
            cmd.extend(["-vf", ",".join(filters)])
            
        # Codec settings
        cmd.extend(["-c:v", "libx264", "-preset", "medium"])
        cmd.extend(["-c:a", "aac", "-b:a", "128k"]) # Standard audio
        
        # Target Size Logic
        if target_size_mb > 0:
            duration = get_video_duration(input_path)
            if duration > 0:
                # Calculate bitrate
                # Size (bits) = Size (MB) * 8 * 1024 * 1024
                # Bitrate (bps) = Size / Duration
                target_total_bits = target_size_mb * 8 * 1024 * 1024
                
                # Reserve space for audio (approx 128kbps)
                audio_bits = 128 * 1024 * duration
                video_bits = target_total_bits - audio_bits
                
                if video_bits < 1:
                    video_bits = 100000 # Minimum safety fallback
                    
                video_bitrate_k = int(video_bits / duration / 1000)
                
                # Single pass bitrate Constrained
                cmd.extend(["-b:v", f"{video_bitrate_k}k"])
                cmd.extend(["-maxrate", f"{int(video_bitrate_k * 1.5)}k"])
                cmd.extend(["-bufsize", f"{int(video_bitrate_k * 2)}k"])
            else:
                return False, "無法讀取影片長度，無法執行指定大小壓縮 (Cannot determine duration)", orig_size, 0
        else:
            # CRF Mode
            cmd.extend(["-crf", str(crf)])
            
        cmd.append(output_path)
        
        # Run ffmpeg
        startupinfo = None
        if os.name == 'nt':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            
        process = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            startupinfo=startupinfo,
            encoding='utf-8',
            errors='replace' # Handle potential encoding issues in ffmpeg output
        )
        
        if process.returncode != 0:
            return False, f"FFmpeg Error: {process.stderr[-200:]}", orig_size, 0
            
        if os.path.exists(output_path):
            new_size = os.path.getsize(output_path)
            return True, "Success", orig_size, new_size
        else:
            return False, "Output file not created", orig_size, 0
            
    except Exception as e:
        return False, str(e), orig_size, 0
