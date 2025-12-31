#!/usr/bin/env python3
"""
照片时间批量修复工具 - 核心处理脚本
功能：从文件名或EXIF信息中提取时间，修改文件的修改时间
"""
import os, re, sys, argparse, json, time, traceback
from datetime import datetime
from pathlib import Path

try:
    import piexif
    from PIL import Image, ImageFile
    ImageFile.LOAD_TRUNCATED_IMAGES = True  # 处理损坏的图片文件
    EXIF_SUPPORT = True
except ImportError:
    print("警告: 未找到piexif或PIL库，EXIF功能不可用")
    print("请运行: pip install pillow piexif")
    EXIF_SUPPORT = False

def setup_argument_parser():
    """设置命令行参数"""
    parser = argparse.ArgumentParser(
        description='批量修改照片时间戳工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
使用示例:
  %(prog)s --directory /photos/2023 --dry-run
  %(prog)s --directory /photos --recursive --report
  
时间解析优先级:
  1. 文件名中的时间戳 (支持多种格式)
  2. EXIF信息中的拍摄时间
  3. 文件系统修改时间 (作为后备)
        '''
    )
    
    parser.add_argument('--directory', '-d', required=True,
                       help='要处理的照片目录路径')
    parser.add_argument('--recursive', '-r', action='store_true',
                       help='递归处理子目录')
    parser.add_argument('--dry-run', '-n', action='store_true',
                       help='试运行，不实际修改文件')
    parser.add_argument('--report', action='store_true',
                       help='生成处理报告')
    parser.add_argument('--verbose', '-v', action='store_true',
                       help='详细输出模式')
    parser.add_argument('--timezone', type=int, default=0,
                       help='时区偏移（小时），例如8表示东八区')
    
    return parser

def parse_time_from_filename(filename):
    """
    从文件名中解析时间戳
    支持多种常见命名格式
    """
    filename = str(filename)
    
    # 定义时间戳模式及其格式
    patterns = [
        # Android/手机常见格式
        (r'IMG[_-](\d{4})(\d{2})(\d{2})[_-](\d{2})(\d{2})(\d{2})', '%Y%m%d_%H%M%S'),
        (r'IMG_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})_\d+', '%Y%m%d_%H%M%S'),  # 带序号的
        (r'PANO_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})', '%Y%m%d_%H%M%S'),  # 全景照片
        
        # iOS/相机常见格式
        (r'(\d{4})-(\d{2})-(\d{2}) (\d{2})\.(\d{2})\.(\d{2})', '%Y-%m-%d %H.%M.%S'),
        (r'(\d{4})-(\d{2})-(\d{2}) (\d{2})-(\d{2})-(\d{2})', '%Y-%m-%d %H-%M-%S'),
        (r'(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})', '%Y%m%d_%H%M%S'),
        
        # 微信/社交软件格式
        (r'wx_camera_(\d{13})', '%Y%m%d%H%M%S'),  # 微信相机时间戳
        (r'mmexport(\d{13})', '%Y%m%d%H%M%S'),    # 微信导出
        
        # 只包含日期的格式
        (r'(\d{4})-(\d{2})-(\d{2})', '%Y-%m-%d'),
        (r'(\d{4})(\d{2})(\d{2})', '%Y%m%d'),
        
        # 视频文件格式
        (r'VID_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})', '%Y%m%d_%H%M%S'),
        
        # 截图格式
        (r'Screenshot_(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})', '%Y%m%d-%H%M%S'),
    ]
    
    for pattern, time_format in patterns:
        match = re.search(pattern, filename)
        if match:
            try:
                # 提取匹配组并组合成时间字符串
                groups = match.groups()
                
                # 处理时间戳格式（如微信的13位时间戳）
                if '13' in time_format:
                    timestamp = int(groups[0][:13]) / 1000  # 毫秒转秒
                    return datetime.fromtimestamp(timestamp)
                
                # 根据捕获组的数量确定格式
                if len(groups) >= 6:
                    time_str = f"{groups[0]}{groups[1]}{groups[2]}_{groups[3]}{groups[4]}{groups[5]}"
                    time_format = '%Y%m%d_%H%M%S'
                elif len(groups) >= 3:
                    time_str = f"{groups[0]}{groups[1]}{groups[2]}"
                    time_format = time_format if '%H' in time_format else '%Y%m%d'
                
                return datetime.strptime(time_str, time_format)
            except (ValueError, IndexError) as e:
                continue
    
    return None

def get_exif_creation_time(filepath):
    """从EXIF信息获取拍摄时间"""
    if not EXIF_SUPPORT:
        return None
    
    try:
        exif_dict = piexif.load(str(filepath))
        
        # 尝试多个EXIF时间字段
        exif_time_fields = [
            piexif.ExifIFD.DateTimeOriginal,  # 原始拍摄时间
            piexif.ExifIFD.DateTimeDigitized,  # 数字化时间
            piexif.ImageIFD.DateTime,         # 修改时间
        ]
        
        for field in exif_time_fields:
            if field in exif_dict.get('Exif', {}) or field in exif_dict.get('0th', {}):
                time_data = exif_dict.get('Exif', {}).get(field) or exif_dict.get('0th', {}).get(field)
                if time_data:
                    time_str = time_data.decode('utf-8', errors='ignore')
                    # EXIF时间格式: "YYYY:MM:DD HH:MM:SS"
                    return datetime.strptime(time_str, '%Y:%m:%d %H:%M:%S')
    except Exception as e:
        if args.verbose:
            print(f"  无法读取EXIF: {filepath.name} - {e}")
    
    return None

def modify_file_timestamp(filepath, new_time, dry_run=False):
    """修改文件时间戳"""
    try:
        timestamp = new_time.timestamp()
        
        if not dry_run:
            # 修改访问时间和修改时间
            os.utime(filepath, (timestamp, timestamp))
            
            # 对于某些文件系统，可能需要额外处理创建时间
            # 这里我们只修改能修改的时间戳
            if args.verbose:
                print(f"  已修改: {new_time.strftime('%Y-%m-%d %H:%M:%S')}")
        
        return True, None
    except Exception as e:
        return False, str(e)

def process_single_file(filepath, dry_run=False, timezone_offset=0):
    """处理单个文件"""
    filename = filepath.name
    
    # 1. 尝试从文件名解析时间
    file_time = parse_time_from_filename(filename)
    source = "文件名"
    
    # 2. 如果文件名无时间，尝试从EXIF获取
    if not file_time and EXIF_SUPPORT:
        file_time = get_exif_creation_time(filepath)
        if file_time:
            source = "EXIF数据"
    
    # 3. 如果仍无时间，使用文件修改时间（不修改）
    if not file_time:
        return False, "无法从文件名或EXIF识别时间"
    
    # 应用时区偏移
    if timezone_offset:
        from datetime import timedelta
        file_time = file_time + timedelta(hours=timezone_offset)
    
    # 修改文件时间戳
    success, error = modify_file_timestamp(filepath, file_time, dry_run)
    
    if success:
        if not dry_run:
            return True, f"成功：{filename} -> 时间已从{source}更新为 {file_time.strftime('%Y-%m-%d %H:%M:%S')}"
        else:
            return True, f"试运行：{filename} -> 将从{source}更新为 {file_time.strftime('%Y-%m-%d %H:%M:%S')}"
    else:
        return False, f"失败：{filename} -> 无法修改时间: {error}"

def process_directory(directory, recursive=False, dry_run=False, report=False, verbose=False, timezone=0):
    """处理目录中的所有图片文件"""
    if not os.path.exists(directory):
        print(f"错误: 目录不存在: {directory}")
        return 0, []
    
    # 支持的图片格式
    image_extensions = ('.jpg', '.jpeg', '.png', '.gif', '.bmp', 
                       '.tiff', '.tif', '.heic', '.heif', '.webp',
                       '.mp4', '.mov', '.avi', '.mkv')  # 视频文件
    
    processed_count = 0
    skipped_files = []
    results = []
    
    print(f"{'试运行模式' if dry_run else '处理模式'}: {directory}")
    print(f"{'递归处理' if recursive else '仅当前目录'}")
    print("-" * 60)
    
    # 收集所有文件
    all_files = []
    if recursive:
        for root, dirs, files in os.walk(directory):
            for file in files:
                if file.lower().endswith(image_extensions):
                    all_files.append(Path(root) / file)
    else:
        for file in os.listdir(directory):
            filepath = Path(directory) / file
            if filepath.is_file() and file.lower().endswith(image_extensions):
                all_files.append(filepath)
    
    total_files = len(all_files)
    print(f"找到 {total_files} 个图片/视频文件")
    
    if total_files == 0:
        return 0, []
    
    # 处理每个文件
    for i, filepath in enumerate(all_files, 1):
        rel_path = filepath.relative_to(directory)
        
        if verbose:
            print(f"[{i}/{total_files}] 处理: {rel_path}")
        
        success, message = process_single_file(filepath, dry_run, timezone)
        
        results.append({
            "file": str(rel_path),
            "success": success,
            "message": message
        })
        
        if success:
            processed_count += 1
            if not verbose:
                print(f"  {message}")
        else:
            skipped_files.append(str(rel_path))
            print(f"  {message}")
    
    # 输出汇总报告
    print("\n" + "=" * 60)
    print("处理完成!")
    print(f"总文件数: {total_files}")
    print(f"成功处理: {processed_count}")
    print(f"跳过文件: {len(skipped_files)}")
    
    if skipped_files and (verbose or report):
        print("\n跳过的文件:")
        for file in skipped_files[:10]:  # 只显示前10个
            print(f"  - {file}")
        if len(skipped_files) > 10:
            print(f"  ... 还有 {len(skipped_files) - 10} 个文件")
    
    # 生成详细报告
    if report:
        report_file = f"photo_time_fix_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        report_data = {
            "directory": directory,
            "processed_at": datetime.now().isoformat(),
            "total_files": total_files,
            "processed_count": processed_count,
            "skipped_count": len(skipped_files),
            "dry_run": dry_run,
            "results": results
        }
        
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(report_data, f, indent=2, ensure_ascii=False)
        
        print(f"\n详细报告已保存: {report_file}")
    
    return processed_count, skipped_files

def main():
    global args
    parser = setup_argument_parser()
    args = parser.parse_args()
    
    # 检查目录是否存在
    if not os.path.exists(args.directory):
        print(f"错误: 目录不存在: {args.directory}")
        sys.exit(1)
    
    # 检查权限
    if not os.access(args.directory, os.R_OK):
        print(f"错误: 无法读取目录（权限不足）: {args.directory}")
        sys.exit(1)
    
    # 开始处理
    try:
        start_time = time.time()
        processed, skipped = process_directory(
            args.directory,
            recursive=args.recursive,
            dry_run=args.dry_run,
            report=args.report,
            verbose=args.verbose,
            timezone=args.timezone
        )
        elapsed_time = time.time() - start_time
        
        print(f"\n耗时: {elapsed_time:.2f} 秒")
        
        # 如果试运行模式，给出提示
        if args.dry_run:
            print("\n" + "!" * 60)
            print("注意：这是试运行模式，未实际修改任何文件")
            print("如需实际修改，请移除 --dry-run 参数")
            print("!" * 60)
        
        if processed > 0 and not args.dry_run:
            print("\n✅ 时间戳修改完成！")
        
    except KeyboardInterrupt:
        print("\n\n处理被用户中断")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ 处理过程中出错: {e}")
        if args.verbose:
            traceback.print_exc()
        sys.exit(1)

if __name__ == '__main__':
    main()