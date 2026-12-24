"""详情上传只提交所见任务范围，不接收可写目录或采购行。"""

from typing import Annotated

from pydantic import AfterValidator, Field, model_validator

from backend.core.dto import StrictModel


def _bounded(value):
    if int(value) > 2**63 - 1:
        raise ValueError("任务编号超出范围")
    return value


TaskId = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,18}$"), AfterValidator(_bounded)]


class TaskUploadScope(StrictModel):
    taskId: TaskId
    memberIds: list[TaskId] | None = Field(default=None, min_length=1, max_length=5000)
    completed: bool = False

    @model_validator(mode="after")
    def check_members(self):
        if self.memberIds is None:
            if self.completed:
                raise ValueError("仅合并任务可指定已完成分组")
        elif len(set(self.memberIds)) != len(self.memberIds):
            raise ValueError("合并任务成员重复")
        return self
