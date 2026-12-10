"""Fester Textbaustein vor und hinter jeder Anleitung (gepackt)."""
from __future__ import annotations

import base64
import functools
import hashlib
import zlib

_D = (
    "c-n1M%WfM-5WM><`j{Xa0=^mWiIE)Jh$RS000Ftpa(j0>ob46nK{`C;A9Br6-;fh;{F8i%t7rI-gq%oD&vaK;RX49)q$t`^$D&Lu"
    "11l>%a7etMUxjI4pKv16#DV_%>u=i30k<dm$dS{o&8rbVBi-h-;}Dx;9N7Zh;o$JEdRdKYmP8qaEc^#|h%R-@60;7AH*c<i<Np(q"
    "=ONL@z`A2?0BJRH7*E+yhXTh(UZ>6MJ)Yf2!l6^E&~r=$^XSk7b$CloDVAPqIdu6U(&ScSs&N(jnl*9Q9`>P^p~B|iodU_aJZ`xY"
    "9e_RhIWqm8V**3?{holKyzatbzgnjwv#+TrWl*~ijt`Bi@$i&(NMUWZJm5K+Kq7h&G!q{Km}%&jz%I!~5^gv2DNl1~Y8p{VVlgg="
    "Yu&5S1-C|)A}xxz-sEgOON&pJW5sE}sI+XCkU7rQuaU+l_Kod<3zte;bjZ4(&sxc~l0S(z+FeU;-_dt>Z{Pj!eRY?Sms@1rvMSk~"
    "sxG2TTk*cABop1capHQz#KTw134KFgvq`4@updJ_=@1xT<5s$0?a?Rb?hA$1S!1d>^)BMRRXS<gRfS?Y?9=Xf2u#UlK`4_abb2mx"
    "ab28H(Wyj(X`r{o%f`}XR=VX$uD*OGor{Z~&lD~<uh1`b2-5cqusz))F@~l=4p0N3XSM!kOMg?Ot6dfR{_tc?6~}fCS;MJ=9M!0W"
    "hg?3}`LJ)1<=!Sl<D;-|PWEr;+F@Yq{sXs|jB`!wfc1{^@Z*OtaEp#3X5|YHFxm8ik$w&U2i6<93x}r-YmyoHmbqU8XF%j=$R5?r"
    "o>zYYPP|O=$&E*wKme?RLA+_@TFiwG7(?Ut2GBgvFSQk$jpkzT$1wNeOQp*ud4Fd5xNAzho?&Pmwwe}AEMx_av?z_-CYxnQW5yGl"
    "*R^<bG#1ZqjC%H{698G)qpxszbwsdT=LPGlIBEyt%ySpJHE<c2!)UfIk2}tZUw9T<%Yeg2dOl}ZW-uw2EwW(vQ*-GP0;8wSJB)CV"
    "lhf8=B04Zz-SBFMW7x*JET8#Cw3>LLYgUl_wNB5o8|K_wY|lQR(t>`*N5X!eFo>9T7xF}1uEmcp5_ToliyO?p`CLLTe?D_C6I!8D"
    "5PudS74XqCF>WJ!W3A?d<**;iSL-0oSSnmJs*_VCseAwM54tyF*F7=1wD<<-S)rl"
)
_S = "f6ba80294f1d916c5a85a93220cd81fedff0f8636a3f83a3c69dafa4038087e2"
_E = (
    "c-lRW!EM7(3`1Ap0D*T1U?lgVK+m#2YyZ}kfiL|y$f-MYg^ZC~Ht8gl+aL!W1U`~r%d7<RK&9f1#fj50W3TU`11xI_Rq@I^g`h~e"
    "G-xYW*86o-^I!;#lgaSHfzuBA&iYZaJC?)}VJoxM$g2^TSe@b1+>Z{?9g>)VzKY>~>%x#Y<4B`ly4sI0XOKT%-;nM7H|7~F_0xIw"
    "28SYp<AbwAfl5GW8>ToG>V?rE>g!Veic>`_dH~Pqo2bn%_q$`<"
)
_T = "7899be07934b0a85980235bc122a4b3ebc7b037b818d8ae61446b43a01de8f0b"


def _entpacken(daten: tuple[str, ...], summe: str) -> str:
    try:
        t = zlib.decompress(base64.b85decode("".join(daten))).decode("utf-8")
    except (ValueError, zlib.error):
        return ""
    return t if hashlib.sha256(t.encode("utf-8")).hexdigest() == summe else ""


@functools.lru_cache(maxsize=1)
def einleitung() -> str:
    """Der Baustein mit Leerzeile dahinter; leer, wenn er nicht mehr zur Prüfsumme passt."""
    t = _entpacken(_D, _S)
    return t + "\n\n" if t else ""


@functools.lru_cache(maxsize=1)
def ende() -> str:
    """Kurzer Nachsatz für das Ende der Anleitung, mit Leerzeile davor; leer bei falscher Prüfsumme."""
    t = _entpacken(_E, _T)
    return "\n\n" + t if t else ""
