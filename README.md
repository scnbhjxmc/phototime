# 照片时间批量修复工具

一个基于Web的批量照片时间修改工具，可将照片的创建时间修改为文件名中的时间。

## 功能特性

- 🖼️ 支持多种图片格式：JPG, PNG, GIF, HEIC, BMP, TIFF 等
- ⏰ 智能时间识别：从文件名或EXIF信息中提取时间戳
- 🌐 网页界面：通过浏览器轻松操作，无需命令行
- 🔄 批量处理：支持递归处理子目录
- 📊 实时进度：处理状态和进度实时显示
- 🐳 Docker部署：一键部署，环境隔离

## 快速开始

### 1. 准备工作

1. 确保NAS已安装Docker和Docker Compose
2. 将整个项目文件夹上传到NAS，例如：`/volume1/docker/phototime`

### 2. 配置路径

**重要**：修改 `docker-compose.yml` 文件，将你的照片目录映射到容器内：

```yaml
volumes:
  # 将 /volume1/photo 替换为你的实际照片路径
  - "/volume1/photo:/photos:rw"