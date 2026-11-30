def respuesta_exitosa(message: str, data=None):
    return {"success": True, "message": message, "data": data}


def respuesta_error(message: str, code: str):
    return {"success": False, "message": message, "code": code}
