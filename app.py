#!/usr/bin/env python3
"""
照片时间批量修复工具 - 后端API服务
功能：提供Web界面和API接口，调用photo_time_fixer.py处理照片
"""
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import os, subprocess, threading, logging, json
from datetime import datetime

# 初始化Flask应用
app = Flask(__name__)
CORS(app)  # 允许跨域请求

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 全局状态变量
processing_status = {
    "is_processing": False,
    "start_time": None,
    "processed_files": 0,
    "total_files": 0,
    "current_file": "",
    "last_error": None
}

def safe_path(base_path, user_input):
    """安全路径验证，防止目录遍历攻击"""
    # 移除多余的点、斜杠等
    cleaned = os.path.normpath(user_input).lstrip('/')
    # 组合路径
    full_path = os.path.join(base_path, cleaned)
    # 确保最终路径仍在基础路径内
    if not os.path.realpath(full_path).startswith(os.path.realpath(base_path)):
        return None
    return full_path

@app.route('/')
def index():
    """提供主页HTML文件"""
    try:
        return send_from_directory('.', 'index.html')
    except FileNotFoundError:
        return "主页文件未找到，请确保index.html存在", 404

@app.route('/api/status', methods=['GET'])
def get_status():
    """获取处理状态"""
    return jsonify(processing_status)

@app.route('/api/check_directory', methods=['POST'])
def check_directory():
    """检查目录是否存在且可访问"""
    data = request.json
    user_path = data.get('directory', '')
    
    if not user_path:
        return jsonify({"valid": False, "message": "请输入目录路径"}), 400
    
    # 安全路径处理
    base_path = "/photos"  # Docker容器内的基础路径
    safe_dir = safe_path(base_path, user_path)
    
    if not safe_dir:
        return jsonify({"valid": False, "message": "无效或不允许的路径"}), 400
    
    # 检查目录是否存在
    if not os.path.exists(safe_dir):
        return jsonify({"valid": False, "message": f"目录不存在: {safe_dir}"}), 404
    
    # 检查是否可读
    if not os.access(safe_dir, os.R_OK):
        return jsonify({"valid": False, "message": f"目录不可读，请检查权限: {safe_dir}"}), 403
    
    # 统计文件数量
    try:
        image_extensions = ('.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.heic')
        all_files = []
        for root, dirs, files in os.walk(safe_dir):
            for file in files:
                if file.lower().endswith(image_extensions):
                    all_files.append(os.path.join(root, file))
        
        return jsonify({
            "valid": True,
            "message": f"目录有效，找到 {len(all_files)} 张图片",
            "file_count": len(all_files),
            "path": safe_dir
        })
    except Exception as e:
        return jsonify({"valid": False, "message": f"扫描目录时出错: {str(e)}"}), 500

@app.route('/api/fix_photos', methods=['POST'])
def fix_photos():
    """开始处理照片时间"""
    global processing_status
    
    # 如果已经在处理中，拒绝新请求
    if processing_status["is_processing"]:
        return jsonify({
            "status": "error",
            "message": "已有任务正在处理，请等待完成"
        }), 409
    
    data = request.json
    user_path = data.get('directory', '')
    
    if not user_path:
        return jsonify({"status": "error", "message": "请输入目录路径"}), 400
    
    # 安全路径处理
    base_path = "/photos"
    safe_dir = safe_path(base_path, user_path)
    
    if not safe_dir or not os.path.exists(safe_dir):
        return jsonify({"status": "error", "message": "无效或目录不存在"}), 400
    
    # 更新状态为处理中
    processing_status.update({
        "is_processing": True,
        "start_time": datetime.now().isoformat(),
        "processed_files": 0,
        "total_files": 0,
        "current_file": "",
        "last_error": None
    })
    
    def process_photos():
        """后台处理线程"""
        global processing_status
        
        try:
            logger.info(f"开始处理目录: {safe_dir}")
            
            # 调用核心处理脚本
            script_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "photo_time_fixer.py")
            cmd = ["python3", script_path, "--directory", safe_dir, "--report"]
            
            # 执行处理脚本
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=3600  # 1小时超时
            )
            
            # 解析输出
            output_lines = result.stdout.split('\n')
            processed = 0
            for line in output_lines:
                if "成功：" in line:
                    processed += 1
            
            # 更新状态
            processing_status.update({
                "is_processing": False,
                "processed_files": processed,
                "current_file": "处理完成",
                "last_error": result.stderr if result.returncode != 0 else None
            })
            
            logger.info(f"处理完成，共处理 {processed} 个文件")
            
        except subprocess.TimeoutExpired:
            logger.error("处理超时")
            processing_status.update({
                "is_processing": False,
                "last_error": "处理超时（超过1小时）"
            })
        except Exception as e:
            logger.error(f"处理出错: {str(e)}")
            processing_status.update({
                "is_processing": False,
                "last_error": str(e)
            })
    
    # 启动后台处理线程
    thread = threading.Thread(target=process_photos, daemon=True)
    thread.start()
    
    return jsonify({
        "status": "started",
        "message": f"已开始处理目录: {safe_dir}",
        "directory": safe_dir
    })

@app.route('/api/stop', methods=['POST'])
def stop_processing():
    """停止处理"""
    global processing_status
    processing_status["is_processing"] = False
    return jsonify({"status": "stopped", "message": "已请求停止处理"})

if __name__ == '__main__':
    # 获取端口设置，默认为5000
    port = int(os.environ.get('PORT', 5000))
    # 生产环境关闭debug模式
    debug = os.environ.get('DEBUG', 'false').lower() == 'true'
    
    logger.info(f"启动照片时间修复服务，端口: {port}")
    app.run(host='0.0.0.0', port=port, debug=debug)