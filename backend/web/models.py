"""DB 모델. 모델·마이그레이션은 backend/web/ 담당(A)만 만든다(SH-009).

사장님 매출·센터 데이터는 DB에 넣지 않는다. 여기엔 운영자 설정만 있다.
"""
from django.db import models


class AppSetting(models.Model):
    """운영자 설정. 줄은 항상 하나(pk=1). admin에서 운영자만 바꾼다(D7·D8, SH-008).

    agent·cards는 Django를 import하지 않으므로 이 값을 직접 읽지 않는다.
    views가 AppSetting.load()로 읽어 함수 인자로 넘긴다.
    """

    delete_enabled = models.BooleanField(
        "결과 삭제 켜짐",
        default=True,
        help_text="끄면 동네 카드 같은 저장 결과를 지우지 않습니다. 업로드 파일·실행 폴더는 이 값과 상관없이 항상 지웁니다.",
    )
    external_ai_enabled = models.BooleanField(
        "외부 AI 켜짐",
        default=True,
        help_text="끄면 외부 AI를 부르지 않고 기본 질문(규칙 기반)으로만 진행합니다.",
    )
    updated_at = models.DateTimeField("마지막 변경", auto_now=True)

    class Meta:
        verbose_name = verbose_name_plural = "운영자 설정"

    def __str__(self):
        return "운영자 설정"

    def save(self, *args, **kwargs):
        self.pk = 1  # 줄을 하나로 고정
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        """설정 한 줄을 읽는다. 없으면 기본값(둘 다 켜짐)으로 만든다."""
        return cls.objects.get_or_create(pk=1)[0]
