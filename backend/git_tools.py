"""Local Git inspection. Paths must come from the selected repo's own worktree list."""
import os, re, subprocess, uuid
from pathlib import Path
from .core import CoreError, run

def git(path,*args):
    return run(["git","--no-optional-locks","--literal-pathspecs","-c","core.fsmonitor=false","-c","core.hooksPath=/dev/null",*args],cwd=str(path))
def worktrees(path):
    result=[]
    for raw in git(path,"worktree","list","--porcelain","-z").split("\0\0"):
        fields={}
        for field in raw.split("\0"):
            key,_,value=field.partition(" ")
            if key:fields[key]=value
        if "worktree" in fields:
            result.append({"path":fields["worktree"],"branch":fields.get("branch","").removeprefix("refs/heads/"),"head":fields.get("HEAD",""),"bare":"bare" in fields,"locked":"locked" in fields,"prunable":"prunable" in fields})
    return result
def inspect_git(path,selected=None,file=None):
    root=Path(git(path,"rev-parse","--show-toplevel").strip()).resolve()
    trees=worktrees(root)
    chosen=Path(selected).resolve() if isinstance(selected,str) and selected else root
    if not any(Path(t["path"]).resolve()==chosen and not t["bare"] and not t["prunable"] for t in trees) or not chosen.is_dir():
        raise CoreError("Choose an available worktree from this repository")
    # NUL-delimited porcelain is safe for spaces, tabs, quotes and renames.
    raw=git(chosen,"status","--porcelain=v1","-z","--untracked-files=all").split("\0")
    rows=[];i=0
    while i<len(raw):
        entry=raw[i];i+=1
        if len(entry)<4:continue
        code=entry[:2];name=entry[3:];old=None
        if "R" in code or "C" in code:
            old=raw[i] if i<len(raw) else None;i+=1
        rows.append({"code":code,"path":name,"old":old})
    result={"root":str(root),"selected":str(chosen),"branch":git(chosen,"branch","--show-current").strip(),"worktrees":trees,"files":rows[:500],"total":len(rows)}
    if file is not None:
        if not isinstance(file,str) or not any(x["path"]==file for x in rows):raise CoreError("File is not in the current Git change list")
        row=next(x for x in rows if x["path"]==file)
        if row["code"]=="??":
            candidate=chosen/file
            if not candidate.is_symlink() and candidate.is_file() and chosen in candidate.resolve().parents:
                with candidate.open("rb") as f: data=f.read(60001)
                result["diff"]={"untracked":"Binary file (preview unavailable)" if b"\0" in data else data[:60000].decode("utf-8","replace"),"truncated":len(data)>60000}
            else:result["diff"]={"untracked":"Preview unavailable (not a regular file)"}
        else:
            paths=[file]+([row["old"]] if row["old"] else [])
            unstaged=git(chosen,"diff","--no-ext-diff","--no-textconv","--",*paths)
            staged=git(chosen,"diff","--cached","--no-ext-diff","--no-textconv","--",*paths)
            result["diff"]={"unstaged":unstaged[:60000],"staged":staged[:60000],"truncated":len(unstaged)>60000 or len(staged)>60000}
    return result
def create_worktree(path,data_dir,branch):
    if not isinstance(branch,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,79}",branch):raise CoreError("Invalid new branch name")
    root=Path(git(path,"rev-parse","--show-toplevel").strip()).resolve()
    git(root,"check-ref-format","--branch",branch)
    dest=Path(data_dir).resolve()/"worktrees"/(root.name[:60]+"-"+uuid.uuid4().hex[:12])
    if root==dest or root in dest.parents:raise CoreError("Worktrees must be outside the source repository")
    dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    git(root,"worktree","add","-b",branch,str(dest),"HEAD")
    return {"path":str(dest),"branch":branch}
