FROM ic-atlas-local/agent-base:20261211 AS cpb-task
COPY runtime/ /opt/chip/
COPY public/ /app/
RUN ["python3", "-B", "-c", "from pathlib import Path\nimport os\nroot=Path('/opt/chip')\nfor relative in ['entrypoint.sh', 'probe.py', 'chipprobe.py', 'start_oracle.sh']:\n    path=root/relative\n    if path.is_file(): path.chmod(0o555 if path.suffix in ('.py','.sh') or path.name in ('probe','start-reference') else 0o444)\n    elif path.is_dir(): path.chmod(0o555)\nroot.chmod(0o555)\nPath('/app/OBSERVE.md').chmod(0o444)\nPath('/usr/local/bin/probe').symlink_to(str(root/'probe.py'))\nsite=Path('/usr/local/lib/python3.12/dist-packages')\nsite.mkdir(parents=True,exist_ok=True)\n(site/'chip_task_path.pth').write_text(str(root)+chr(10)+str(root/'bin')+chr(10))\nfor path in ['/app/submission','/logs/agent','/app/build']:\n    p=Path(path);p.mkdir(parents=True,exist_ok=True);os.chown(p,1000,1000);p.chmod(0o755)\n"]
ENV DEBIAN_FRONTEND="noninteractive"
ENV OMP_NUM_THREADS="1"
ENV OPENBLAS_NUM_THREADS="1"
ENV PATH="/opt/ppa-cad/bin:/opt/hdl-tools/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/opt/chip:/opt/chip/bin:/opt/cad/bin"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV PYTHONPATH="/opt/chip:/opt/chip/bin"
ENV TMPDIR="/scratch"
ENV YOSYS_MAX_THREADS="4"
USER 1000:1000
WORKDIR /app
ENTRYPOINT ["/opt/chip/entrypoint.sh"]
CMD ["sleep", "infinity"]
USER root
RUN rm -rf /opt/chip/shared /opt/ppa-cad/native-runtime-manifest.json /opt/chip/technology-power-v34/runtime-pins.json /opt/chip/technology-power-v34/sources/actual-build-evidence /opt/chip/technology-power-v34/sources/actual-build-execution.json /opt/chip/technology-power-v34/sources/source-change.json
COPY technology-readme.txt /opt/chip/technology-power-v34/README.md
USER 1000:1000
