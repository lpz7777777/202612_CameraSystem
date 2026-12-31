"""Simulated 700D body with pinned S35.1 and S36 releases."""
from inherit import load

load(globals())


class Release(Release):
    def check(self):
        super().check()
        seal = ROOT / "firmware" / self.name / "release.sha256"
        check(seal.read_bytes() == Path(str(self.build)+".sha256").read_bytes(),
              self.name+" differs from the pinned manifest")
