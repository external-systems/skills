# scripts/mdmesh-api.py (standard library only) and assets/chart/files/fetch.sh.
{pkgs}: {
  packages = with pkgs; [curl jq kubernetes-helm];
  python = _: [];
}
