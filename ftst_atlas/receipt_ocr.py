"""Local worker for explicitly requested receipt suggestions, invoked in isolation."""
import os
from pathlib import Path
import resource
import sys


def recognize(source, target, raster=False):
    resource.setrlimit(resource.RLIMIT_AS, (768 << 20, 768 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16 << 20, 16 << 20))
    if raster:
        from pypdf import PdfReader
        reader = PdfReader(source)
        if reader.is_encrypted or len(reader.pages) != 1:
            raise ValueError('Single-page scans only')
        os.execlp('pdftoppm', 'pdftoppm', '-f', '1', '-l', '1', '-singlefile',
                  '-scale-to', '2000', '-gray', '-png', source, target)
    from PIL import Image, ImageOps
    with Image.open(source, formats=('PNG', 'JPEG')) as image:
        if image.width * image.height > 16000000:
            raise ValueError('Image limit')
        normalized = Path(target).with_suffix('.png')
        ImageOps.exif_transpose(image).convert('L').save(normalized)
    resource.setrlimit(resource.RLIMIT_FSIZE, (128 << 10, 128 << 10))
    os.environ['OMP_THREAD_LIMIT'] = '1'
    os.execlp('tesseract', 'tesseract', str(normalized), target, '-l', 'eng', '--psm', '6')


if __name__ == '__main__':
    recognize(*sys.argv[1:])
