void zcuGo(OhtVehicle u)
{/*ALCODESTART::1796763750527*/
if (time() >= u.stopUntil - 1e-9) u.setMaximumSpeed(5, MPS);
/*ALCODEEND*/}

