"""Frozen desktop and console worker entry point."""
import multiprocessing
import sys
from runtime_paths import prepare_runtime

if __name__ == "__main__":
    multiprocessing.freeze_support()
    prepare_runtime()
    if len(sys.argv)>2 and sys.argv[1] == "--worker":
        module = sys.argv[2]
        sys.argv = [sys.argv[0]]+sys.argv[3:]
        if module == "vocal_separation":
            from vocal_separation import main
        elif module == "youtube_audio":
            from youtube_audio import main
        else:
            raise SystemExit("Unknown worker")
        main()
    elif "--smoke-test" in sys.argv:
        from tools.frozen_smoke import main
        main()
    else:
        from app import main
        main()
